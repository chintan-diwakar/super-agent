"""Vector storage for semantic search and self-learning."""

import json
import logging
import pickle
from typing import Optional
import numpy as np

logger = logging.getLogger(__name__)


class VectorStore:
    """Simple vector store using OpenAI embeddings."""

    def __init__(self, db, openai_client, model: str = "text-embedding-3-small"):
        self.db = db
        self.openai = openai_client
        self.model = model
        self.embedding_dim = 1536  # OpenAI embedding dimension

    def get_embedding(self, text: str) -> list[float]:
        """Get embedding for a text using OpenAI."""
        try:
            response = self.openai.embeddings.create(
                model=self.model,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Error getting embedding: {e}")
            return None

    def store_embedding(self, entity_type: str, entity_id: int, content: str,
                       metadata: dict = None) -> bool:
        """Store an embedding in the database."""
        try:
            embedding = self.get_embedding(content)
            if not embedding:
                return False

            # Serialize embedding
            embedding_blob = pickle.dumps(np.array(embedding, dtype=np.float32))

            with self.db.get_connection() as conn:
                conn.execute(
                    """INSERT OR REPLACE INTO embeddings
                       (entity_type, entity_id, content, embedding, metadata)
                       VALUES (?, ?, ?, ?, ?)""",
                    (entity_type, entity_id, content,
                     embedding_blob, json.dumps(metadata) if metadata else None)
                )
            return True
        except Exception as e:
            logger.error(f"Error storing embedding: {e}")
            return False

    def search_similar(self, query: str, entity_type: str = None,
                      top_k: int = 5, threshold: float = 0.7) -> list[dict]:
        """Search for similar items using cosine similarity."""
        try:
            query_embedding = self.get_embedding(query)
            if not query_embedding:
                return []

            query_vec = np.array(query_embedding, dtype=np.float32)

            with self.db.get_connection() as conn:
                if entity_type:
                    cursor = conn.execute(
                        "SELECT * FROM embeddings WHERE entity_type = ?",
                        (entity_type,)
                    )
                else:
                    cursor = conn.execute("SELECT * FROM embeddings")

                results = []
                for row in cursor.fetchall():
                    stored_embedding = pickle.loads(row['embedding'])
                    similarity = self._cosine_similarity(query_vec, stored_embedding)

                    if similarity >= threshold:
                        results.append({
                            'id': row['id'],
                            'entity_type': row['entity_type'],
                            'entity_id': row['entity_id'],
                            'content': row['content'],
                            'metadata': json.loads(row['metadata']) if row['metadata'] else {},
                            'similarity': float(similarity)
                        })

                # Sort by similarity and return top_k
                results.sort(key=lambda x: x['similarity'], reverse=True)
                return results[:top_k]

        except Exception as e:
            logger.error(f"Error searching embeddings: {e}")
            return []

    def _cosine_similarity(self, vec1: np.ndarray, vec2: np.ndarray) -> float:
        """Calculate cosine similarity between two vectors."""
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot_product / (norm1 * norm2)

    def index_task(self, task: dict) -> bool:
        """Index a task for semantic search."""
        content = f"{task['title']}. {task.get('description', '')}"
        metadata = {
            'task_id': task['id'],
            'status': task.get('status'),
            'priority': task.get('priority'),
            'assignee': task.get('assignee_name')
        }
        return self.store_embedding('task', task['id'], content, metadata)

    def index_project(self, project: dict) -> bool:
        """Index a project for semantic search."""
        content = f"{project['name']}. {project.get('description', '')}"
        metadata = {
            'project_id': project['id'],
            'status': project.get('status'),
            'owner': project.get('owner_name')
        }
        return self.store_embedding('project', project['id'], content, metadata)

    def index_interaction(self, user_id: int, message: str, response: str,
                         intent: str = None) -> bool:
        """Index a user interaction for learning patterns."""
        content = f"User: {message}"
        metadata = {
            'user_id': user_id,
            'response_summary': response[:200] if response else None,
            'intent': intent
        }
        return self.store_embedding('interaction', user_id, content, metadata)

    def find_similar_tasks(self, query: str, top_k: int = 5) -> list[dict]:
        """Find tasks similar to a query."""
        return self.search_similar(query, entity_type='task', top_k=top_k)

    def find_similar_projects(self, query: str, top_k: int = 5) -> list[dict]:
        """Find projects similar to a query."""
        return self.search_similar(query, entity_type='project', top_k=top_k)

    def learn_user_pattern(self, user_id: int, pattern: str, action: str) -> bool:
        """Learn a user's behavioral pattern."""
        content = f"Pattern: {pattern}. Action: {action}"
        metadata = {
            'user_id': user_id,
            'pattern': pattern,
            'action': action
        }
        return self.store_embedding('user_pattern', user_id, content, metadata)

    def get_user_patterns(self, user_id: int, query: str) -> list[dict]:
        """Get relevant learned patterns for a user."""
        results = self.search_similar(query, entity_type='user_pattern', top_k=3)
        return [r for r in results if r['metadata'].get('user_id') == user_id]
