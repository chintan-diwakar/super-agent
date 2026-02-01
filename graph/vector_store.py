"""ChromaDB Vector Store for Super Agent - Semantic Search & Learning."""

import logging
from typing import Optional, List
from pathlib import Path

try:
    import chromadb
    from chromadb.config import Settings
    CHROMADB_AVAILABLE = True
except ImportError:
    CHROMADB_AVAILABLE = False
    chromadb = None

from langchain_openai import OpenAIEmbeddings

logger = logging.getLogger(__name__)


class SuperAgentVectorStore:
    """
    Vector store for semantic search and learning using ChromaDB.

    Collections:
    - tasks: Task titles and descriptions for semantic search
    - projects: Project information for search
    - interactions: User interaction patterns for learning
    - knowledge: Project knowledge base entries
    """

    def __init__(self, persist_directory: str = "data/chroma"):
        """
        Initialize the vector store.

        Args:
            persist_directory: Directory for ChromaDB persistence
        """
        if not CHROMADB_AVAILABLE:
            logger.warning("ChromaDB not available. Vector search disabled.")
            self.client = None
            self.embeddings = None
            return

        # Ensure directory exists
        Path(persist_directory).mkdir(parents=True, exist_ok=True)

        # Initialize ChromaDB with persistence
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )

        # Initialize OpenAI embeddings
        self.embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

        # Get or create collections
        self.tasks_collection = self.client.get_or_create_collection(
            name="tasks",
            metadata={"description": "Task titles and descriptions"}
        )

        self.projects_collection = self.client.get_or_create_collection(
            name="projects",
            metadata={"description": "Project information"}
        )

        self.interactions_collection = self.client.get_or_create_collection(
            name="interactions",
            metadata={"description": "User interaction patterns"}
        )

        self.knowledge_collection = self.client.get_or_create_collection(
            name="knowledge",
            metadata={"description": "Project knowledge base"}
        )

        logger.info(f"Vector store initialized at {persist_directory}")

    def _is_available(self) -> bool:
        """Check if vector store is available."""
        return self.client is not None

    # ==================== TASK OPERATIONS ====================

    def index_task(self, task: dict) -> bool:
        """
        Index a task for semantic search.

        Args:
            task: Task dict with id, title, description, etc.

        Returns:
            Success status
        """
        if not self._is_available():
            return False

        try:
            task_id = str(task['id'])
            content = f"{task['title']}. {task.get('description', '')}"

            # Get embedding
            embedding = self.embeddings.embed_query(content)

            # Upsert to collection
            self.tasks_collection.upsert(
                ids=[task_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[{
                    "task_id": task['id'],
                    "title": task['title'],
                    "status": task.get('status', 'unknown'),
                    "priority": task.get('priority', 'medium'),
                    "project_id": str(task.get('project_id', '')),
                    "assignee": task.get('assignee_name', '')
                }]
            )

            logger.debug(f"Indexed task {task_id}")
            return True

        except Exception as e:
            logger.error(f"Error indexing task: {e}")
            return False

    def search_tasks(self, query: str, limit: int = 5,
                    project_id: int = None) -> List[dict]:
        """
        Search tasks semantically.

        Args:
            query: Search query
            limit: Max results
            project_id: Optional filter by project

        Returns:
            List of matching tasks with scores
        """
        if not self._is_available():
            return []

        try:
            embedding = self.embeddings.embed_query(query)

            where_filter = None
            if project_id:
                where_filter = {"project_id": str(project_id)}

            results = self.tasks_collection.query(
                query_embeddings=[embedding],
                n_results=limit,
                where=where_filter
            )

            tasks = []
            if results['ids'] and results['ids'][0]:
                for i, task_id in enumerate(results['ids'][0]):
                    tasks.append({
                        "task_id": int(task_id),
                        "content": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "distance": results['distances'][0][i] if results['distances'] else 0
                    })

            return tasks

        except Exception as e:
            logger.error(f"Error searching tasks: {e}")
            return []

    # ==================== PROJECT OPERATIONS ====================

    def index_project(self, project: dict) -> bool:
        """Index a project for semantic search."""
        if not self._is_available():
            return False

        try:
            project_id = str(project['id'])
            content = f"{project['name']}. {project.get('description', '')}"

            embedding = self.embeddings.embed_query(content)

            self.projects_collection.upsert(
                ids=[project_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[{
                    "project_id": project['id'],
                    "name": project['name'],
                    "status": project.get('status', 'active'),
                    "owner": project.get('owner_name', '')
                }]
            )

            return True

        except Exception as e:
            logger.error(f"Error indexing project: {e}")
            return False

    def search_projects(self, query: str, limit: int = 5) -> List[dict]:
        """Search projects semantically."""
        if not self._is_available():
            return []

        try:
            embedding = self.embeddings.embed_query(query)

            results = self.projects_collection.query(
                query_embeddings=[embedding],
                n_results=limit
            )

            projects = []
            if results['ids'] and results['ids'][0]:
                for i, project_id in enumerate(results['ids'][0]):
                    projects.append({
                        "project_id": int(project_id),
                        "content": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "distance": results['distances'][0][i] if results['distances'] else 0
                    })

            return projects

        except Exception as e:
            logger.error(f"Error searching projects: {e}")
            return []

    # ==================== INTERACTION LEARNING ====================

    def learn_interaction(self, user_id: str, message: str,
                         intent: str, response_type: str) -> bool:
        """
        Learn from a user interaction for pattern recognition.

        Args:
            user_id: User's ID
            message: User's message
            intent: Detected intent
            response_type: Type of response given

        Returns:
            Success status
        """
        if not self._is_available():
            return False

        try:
            import uuid
            interaction_id = str(uuid.uuid4())

            embedding = self.embeddings.embed_query(message)

            self.interactions_collection.add(
                ids=[interaction_id],
                embeddings=[embedding],
                documents=[message],
                metadatas=[{
                    "user_id": user_id,
                    "intent": intent,
                    "response_type": response_type
                }]
            )

            return True

        except Exception as e:
            logger.error(f"Error learning interaction: {e}")
            return False

    def find_similar_interactions(self, message: str, user_id: str = None,
                                  limit: int = 3) -> List[dict]:
        """Find similar past interactions for pattern matching."""
        if not self._is_available():
            return []

        try:
            embedding = self.embeddings.embed_query(message)

            where_filter = None
            if user_id:
                where_filter = {"user_id": user_id}

            results = self.interactions_collection.query(
                query_embeddings=[embedding],
                n_results=limit,
                where=where_filter
            )

            interactions = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    interactions.append({
                        "message": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "distance": results['distances'][0][i] if results['distances'] else 0
                    })

            return interactions

        except Exception as e:
            logger.error(f"Error finding similar interactions: {e}")
            return []

    # ==================== KNOWLEDGE BASE ====================

    def add_knowledge(self, project_id: int, knowledge_type: str,
                     title: str, content: str, tags: List[str] = None) -> bool:
        """
        Add knowledge entry to a project.

        Args:
            project_id: Project ID
            knowledge_type: Type (decision, blocker, lesson, etc.)
            title: Knowledge title
            content: Knowledge content
            tags: Optional tags

        Returns:
            Success status
        """
        if not self._is_available():
            return False

        try:
            import uuid
            knowledge_id = str(uuid.uuid4())

            full_content = f"{title}. {content}"
            embedding = self.embeddings.embed_query(full_content)

            self.knowledge_collection.add(
                ids=[knowledge_id],
                embeddings=[embedding],
                documents=[full_content],
                metadatas=[{
                    "project_id": str(project_id),
                    "knowledge_type": knowledge_type,
                    "title": title,
                    "tags": ",".join(tags) if tags else ""
                }]
            )

            return True

        except Exception as e:
            logger.error(f"Error adding knowledge: {e}")
            return False

    def search_knowledge(self, query: str, project_id: int = None,
                        knowledge_type: str = None, limit: int = 5) -> List[dict]:
        """Search project knowledge base."""
        if not self._is_available():
            return []

        try:
            embedding = self.embeddings.embed_query(query)

            where_filter = {}
            if project_id:
                where_filter["project_id"] = str(project_id)
            if knowledge_type:
                where_filter["knowledge_type"] = knowledge_type

            results = self.knowledge_collection.query(
                query_embeddings=[embedding],
                n_results=limit,
                where=where_filter if where_filter else None
            )

            knowledge = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    knowledge.append({
                        "content": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "distance": results['distances'][0][i] if results['distances'] else 0
                    })

            return knowledge

        except Exception as e:
            logger.error(f"Error searching knowledge: {e}")
            return []

    # ==================== SKILL LEARNING ====================

    def index_skill(self, skill: dict) -> bool:
        """Index a learned skill for semantic search.

        Args:
            skill: Skill dict with id, name, description, trigger_phrases, instructions

        Returns:
            Success status
        """
        if not self._is_available():
            return False

        try:
            skill_id = str(skill['id'])

            # Combine all searchable content
            triggers = skill.get('trigger_phrases', [])
            if isinstance(triggers, str):
                import json
                triggers = json.loads(triggers)

            content = f"{skill['name']}. {skill['description']}. Triggers: {', '.join(triggers)}. {skill.get('instructions', '')}"

            embedding = self.embeddings.embed_query(content)

            # Get or create skills collection
            if not hasattr(self, 'skills_collection'):
                self.skills_collection = self.client.get_or_create_collection(
                    name="skills",
                    metadata={"description": "Learned skills and capabilities"}
                )

            self.skills_collection.upsert(
                ids=[skill_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[{
                    "skill_id": skill['id'],
                    "name": skill['name'],
                    "skill_type": skill.get('skill_type', 'workflow'),
                    "agent": skill.get('agent', 'all'),
                    "triggers": ', '.join(triggers)
                }]
            )

            logger.debug(f"Indexed skill {skill_id}: {skill['name']}")
            return True

        except Exception as e:
            logger.error(f"Error indexing skill: {e}")
            return False

    def search_skills(self, query: str, agent: str = None, limit: int = 5) -> List[dict]:
        """Search skills semantically.

        Args:
            query: Search query
            agent: Filter by agent ('hr', 'product', or None for all)
            limit: Max results

        Returns:
            List of matching skills with similarity scores
        """
        if not self._is_available():
            return []

        try:
            # Get or create skills collection
            if not hasattr(self, 'skills_collection'):
                self.skills_collection = self.client.get_or_create_collection(
                    name="skills",
                    metadata={"description": "Learned skills and capabilities"}
                )

            embedding = self.embeddings.embed_query(query)

            where_filter = None
            if agent:
                where_filter = {"$or": [{"agent": agent}, {"agent": "all"}]}

            results = self.skills_collection.query(
                query_embeddings=[embedding],
                n_results=limit,
                where=where_filter
            )

            skills = []
            if results['ids'] and results['ids'][0]:
                for i, skill_id in enumerate(results['ids'][0]):
                    distance = results['distances'][0][i] if results['distances'] else 0
                    # Convert distance to similarity (lower distance = higher similarity)
                    similarity = max(0, 1 - distance)

                    skills.append({
                        "skill_id": int(skill_id),
                        "content": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "similarity": round(similarity, 3),
                        "distance": distance
                    })

            return skills

        except Exception as e:
            logger.error(f"Error searching skills: {e}")
            return []

    def find_best_skill_match(self, message: str, agent: str = None,
                              min_similarity: float = 0.7) -> Optional[dict]:
        """Find the best matching skill for a message.

        Args:
            message: User's message
            agent: Which agent is searching
            min_similarity: Minimum similarity threshold

        Returns:
            Best matching skill or None
        """
        skills = self.search_skills(message, agent=agent, limit=1)

        if skills and skills[0]['similarity'] >= min_similarity:
            return skills[0]

        return None

    # ==================== EXPERIENCE LEARNING ====================

    def index_experience(self, experience: dict) -> bool:
        """Index a learning experience for pattern matching.

        Args:
            experience: Experience dict with user_message, agent_response, outcome, etc.

        Returns:
            Success status
        """
        if not self._is_available():
            return False

        try:
            import uuid
            exp_id = str(experience.get('id', uuid.uuid4()))

            content = f"Message: {experience['user_message']}. Response: {experience['agent_response']}"

            embedding = self.embeddings.embed_query(content)

            # Get or create experiences collection
            if not hasattr(self, 'experiences_collection'):
                self.experiences_collection = self.client.get_or_create_collection(
                    name="experiences",
                    metadata={"description": "Learning experiences for pattern matching"}
                )

            self.experiences_collection.upsert(
                ids=[exp_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[{
                    "pattern_type": experience.get('pattern_type', 'success'),
                    "outcome": experience.get('outcome', 'neutral'),
                    "agent": experience.get('agent', ''),
                    "learned_action": experience.get('learned_action', '')
                }]
            )

            return True

        except Exception as e:
            logger.error(f"Error indexing experience: {e}")
            return False

    def find_similar_experiences(self, message: str, outcome: str = 'positive',
                                  limit: int = 3) -> List[dict]:
        """Find similar past experiences for learning.

        Args:
            message: Current user message
            outcome: Filter by outcome ('positive', 'negative', 'neutral')
            limit: Max results

        Returns:
            List of similar experiences
        """
        if not self._is_available():
            return []

        try:
            if not hasattr(self, 'experiences_collection'):
                self.experiences_collection = self.client.get_or_create_collection(
                    name="experiences",
                    metadata={"description": "Learning experiences for pattern matching"}
                )

            embedding = self.embeddings.embed_query(message)

            where_filter = {"outcome": outcome} if outcome else None

            results = self.experiences_collection.query(
                query_embeddings=[embedding],
                n_results=limit,
                where=where_filter
            )

            experiences = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    experiences.append({
                        "content": results['documents'][0][i] if results['documents'] else "",
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                        "distance": results['distances'][0][i] if results['distances'] else 0
                    })

            return experiences

        except Exception as e:
            logger.error(f"Error finding similar experiences: {e}")
            return []

    # ==================== BULK OPERATIONS ====================

    def reindex_all_tasks(self, db) -> int:
        """Reindex all tasks from database."""
        if not self._is_available():
            return 0

        count = 0
        try:
            # Get all tasks (would need a method in db.py)
            # For now, this is a placeholder
            logger.info("Bulk task reindexing not implemented yet")
            return count
        except Exception as e:
            logger.error(f"Error reindexing tasks: {e}")
            return count

    def reindex_all_projects(self, db) -> int:
        """Reindex all projects from database."""
        if not self._is_available():
            return 0

        count = 0
        try:
            projects = db.get_all_projects()
            for project in projects:
                if self.index_project(project):
                    count += 1
            logger.info(f"Reindexed {count} projects")
            return count
        except Exception as e:
            logger.error(f"Error reindexing projects: {e}")
            return count

    def reindex_all_skills(self, db) -> int:
        """Reindex all skills from database."""
        if not self._is_available():
            return 0

        count = 0
        try:
            skills = db.get_all_skills()
            for skill in skills:
                if self.index_skill(skill):
                    count += 1
            logger.info(f"Reindexed {count} skills")
            return count
        except Exception as e:
            logger.error(f"Error reindexing skills: {e}")
            return count


# Singleton instance
_vector_store: Optional[SuperAgentVectorStore] = None


def get_vector_store() -> Optional[SuperAgentVectorStore]:
    """Get the singleton vector store instance."""
    return _vector_store


def initialize_vector_store(persist_directory: str = "data/chroma") -> SuperAgentVectorStore:
    """Initialize the singleton vector store."""
    global _vector_store
    _vector_store = SuperAgentVectorStore(persist_directory)
    return _vector_store
