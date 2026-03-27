"""
Semantic Matching Module
Uses sentence transformers for intelligent semantic similarity matching
"""
import os
from pypdf import PdfReader
from typing import List, Dict, Tuple, Optional, Set
import numpy as np
import spacy
nlp = spacy.load("en_core_web_sm")


try:
    from sentence_transformers import SentenceTransformer
    SEMANTIC_AVAILABLE = True
except ImportError:
    SEMANTIC_AVAILABLE = False
    print("Warning: sentence-transformers not installed. Install with: pip install sentence-transformers")

try:
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False


class SemanticMatcher:
    """
    Semantic matching using sentence transformers.
    Matches skills, job titles, and descriptions based on meaning, not just keywords.
    """
    
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2'):
        """
        Initialize semantic matcher.
        
        Args:
            model_name: Sentence transformer model to use
                       'all-MiniLM-L6-v2' - Fast, lightweight (80MB)
                       'all-mpnet-base-v2' - More accurate (420MB)
        """
        if not SEMANTIC_AVAILABLE:
            raise ImportError(
                "sentence-transformers required. Install with: pip install sentence-transformers"
            )
        
        self.model = SentenceTransformer(model_name)
        self._embedding_cache = {}
    
    def get_embedding(self, text: str) -> np.ndarray:
        """
        Get embedding for text with caching.
        """
        if text not in self._embedding_cache:
            self._embedding_cache[text] = self.model.encode(text, convert_to_numpy=True)
        return self._embedding_cache[text]
    
    def get_embeddings(self, texts: List[str]) -> np.ndarray:
        """
        Get embeddings for multiple texts efficiently.
        """
        # Check which texts are not cached
        uncached_texts = [t for t in texts if t not in self._embedding_cache]
        
        if uncached_texts:
            # Encode uncached texts in batch
            embeddings = self.model.encode(uncached_texts, convert_to_numpy=True)
            # Cache them
            for text, emb in zip(uncached_texts, embeddings):
                self._embedding_cache[text] = emb
        
        # Return all embeddings from cache
        return np.array([self._embedding_cache[t] for t in texts])
    
    def compute_similarity(self, text1: str, text2: str) -> float:
        """
        Compute semantic similarity between two texts.
        Returns score between 0 and 1.
        """
        emb1 = self.get_embedding(text1)
        emb2 = self.get_embedding(text2)
        
        # Cosine similarity
        similarity = cosine_similarity([emb1], [emb2])[0][0]
        return float(similarity)
    
    def find_best_match(
        self, 
        query: str, 
        candidates: List[str],
        threshold: float = 0.5
    ) -> Optional[Tuple[str, float]]:
        """
        Find the best matching candidate for a query.
        
        Args:
            query: Text to match
            candidates: List of candidate texts
            threshold: Minimum similarity score (0-1)
        
        Returns:
            Tuple of (best_match, score) or None if no match above threshold
        """
        if not candidates:
            return None
        
        query_emb = self.get_embedding(query)
        candidate_embs = self.get_embeddings(candidates)
        
        # Compute similarities
        similarities = cosine_similarity([query_emb], candidate_embs)[0]
        
        # Find best match
        best_idx = np.argmax(similarities)
        best_score = similarities[best_idx]
        
        if best_score >= threshold:
            return (candidates[best_idx], float(best_score))
        
        return None
    
    def find_all_matches(
        self,
        queries: List[str],
        candidates: List[str],
        threshold: float = 0.5
    ) -> List[Dict]:
        """
        Find matches for multiple queries efficiently.
        
        Returns:
            List of dicts with 'query', 'match', 'score' for each query
        """
        if not queries or not candidates:
            return []
        
        query_embs = self.get_embeddings(queries)
        candidate_embs = self.get_embeddings(candidates)
        
        # Compute all similarities at once
        similarities = cosine_similarity(query_embs, candidate_embs)
        
        matches = []
        for i, query in enumerate(queries):
            best_idx = np.argmax(similarities[i])
            best_score = similarities[i][best_idx]
            
            if best_score >= threshold:
                matches.append({
                    'query': query,
                    'match': candidates[best_idx],
                    'score': float(best_score)
                })
            else:
                matches.append({
                    'query': query,
                    'match': None,
                    'score': 0.0
                })
        
        return matches
    
    def match_skills_semantic(
        self,
        jd_skills: List[str],
        resume_skills: List[str],
        exact_match_threshold: float = 0.85,
        partial_match_threshold: float = 0.65
    ) -> Dict:
        """
        Match job description skills to resume skills using semantic similarity.
        
        Args:
            jd_skills: Required skills from job description
            resume_skills: Skills found in resume
            exact_match_threshold: Score above this counts as exact match
            partial_match_threshold: Score above this counts as partial match
        
        Returns:
            Dict with matched, partial, and unmatched skills
        """
        if not jd_skills:
            return {
                'exact_matches': [],
                'partial_matches': [],
                'unmatched': [],
                'total_jd_skills': 0,
                'exact_match_count': 0,
                'partial_match_count': 0
            }
        
        if not resume_skills:
            return {
                'exact_matches': [],
                'partial_matches': [],
                'unmatched': jd_skills,
                'total_jd_skills': len(jd_skills),
                'exact_match_count': 0,
                'partial_match_count': 0
            }
        
        jd_embs = self.get_embeddings(jd_skills)
        resume_embs = self.get_embeddings(resume_skills)
        
        # Compute all similarities
        similarities = cosine_similarity(jd_embs, resume_embs)
        
        exact_matches = []
        partial_matches = []
        unmatched = []
        
        used_resume_skills = set()
        
        for i, jd_skill in enumerate(jd_skills):
            best_idx = np.argmax(similarities[i])
            best_score = similarities[i][best_idx]
            best_resume_skill = resume_skills[best_idx]
            
            if best_score >= exact_match_threshold and best_resume_skill not in used_resume_skills:
                exact_matches.append({
                    'jd_skill': jd_skill,
                    'resume_skill': best_resume_skill,
                    'similarity': float(best_score)
                })
                used_resume_skills.add(best_resume_skill)
            elif best_score >= partial_match_threshold and best_resume_skill not in used_resume_skills:
                partial_matches.append({
                    'jd_skill': jd_skill,
                    'resume_skill': best_resume_skill,
                    'similarity': float(best_score)
                })
                used_resume_skills.add(best_resume_skill)
            else:
                unmatched.append(jd_skill)
        
        return {
            'exact_matches': exact_matches,
            'partial_matches': partial_matches,
            'unmatched': unmatched,
            'total_jd_skills': len(jd_skills),
            'exact_match_count': len(exact_matches),
            'partial_match_count': len(partial_matches)
        }
    
    def match_job_titles_semantic(
        self,
        target_title: str,
        resume_titles: List[str],
        threshold: float = 0.6
    ) -> List[Dict]:
        """
        Match a target job title to resume job titles semantically.
        
        Args:
            target_title: Job title from JD
            resume_titles: Job titles from resume
            threshold: Minimum similarity
        
        Returns:
            List of matches sorted by similarity
        """
        if not resume_titles:
            return []
        
        target_emb = self.get_embedding(target_title)
        title_embs = self.get_embeddings(resume_titles)
        
        similarities = cosine_similarity([target_emb], title_embs)[0]
        
        matches = []
        for i, title in enumerate(resume_titles):
            score = similarities[i]
            if score >= threshold:
                matches.append({
                    'resume_title': title,
                    'similarity': float(score)
                })
        
        # Sort by similarity (highest first)
        matches.sort(key=lambda x: x['similarity'], reverse=True)
        
        return matches
    
    def extract_relevant_experience_semantic(
        self,
        jd_description: str,
        experience_sections: List[str],
        top_k: int = 3
    ) -> List[Tuple[str, float]]:
        """
        Find most relevant experience sections based on JD.
        
        Args:
            jd_description: Full job description
            experience_sections: List of experience bullet points/sections
            top_k: Number of top matches to return
        
        Returns:
            List of (experience_text, relevance_score) tuples
        """
        if not experience_sections:
            return []
        
        jd_emb = self.get_embedding(jd_description)
        exp_embs = self.get_embeddings(experience_sections)
        
        similarities = cosine_similarity([jd_emb], exp_embs)[0]
        
        # Get top k
        top_indices = np.argsort(similarities)[::-1][:top_k]
        
        results = [
            (experience_sections[i], float(similarities[i]))
            for i in top_indices
        ]
        
        return results
    
    def compute_overall_fit_score(
        self,
        jd_full_text: str,
        resume_full_text: str
    ) -> float:
        """
        Compute overall semantic fit between JD and resume.
        
        Returns:
            Similarity score between 0 and 1
        """
        jd_emb = self.get_embedding(jd_full_text)
        resume_emb = self.get_embedding(resume_full_text)
        
        similarity = cosine_similarity([jd_emb], [resume_emb])[0][0]
        return float(similarity)


class HybridMatcher:
    """
    Combines exact matching, synonym matching, and semantic matching
    for best results.
    """
    
    def __init__(self, use_semantic: bool = True):
        """
        Initialize hybrid matcher.
        
        Args:
            use_semantic: Whether to use semantic matching (requires sentence-transformers)
        """
        self.use_semantic = use_semantic and SEMANTIC_AVAILABLE
        
        if self.use_semantic:
            self.semantic_matcher = SemanticMatcher()
        
        # Synonym dictionary (from original system)
        self.synonyms = {
            'python': ['python', 'py', 'python3'],
            'javascript': ['javascript', 'js', 'ecmascript', 'es6', 'es2015'],
            'typescript': ['typescript', 'ts'],
            'react': ['react', 'reactjs', 'react.js'],
            'angular': ['angular', 'angularjs', 'angular.js'],
            'vue': ['vue', 'vuejs', 'vue.js'],
            'node': ['node', 'nodejs', 'node.js'],
            'django': ['django'],
            'flask': ['flask'],
            'express': ['express', 'expressjs', 'express.js'],
            'aws': ['aws', 'amazon web services'],
            'azure': ['azure', 'microsoft azure'],
            'gcp': ['gcp', 'google cloud', 'google cloud platform'],
            'docker': ['docker', 'containerization'],
            'kubernetes': ['kubernetes', 'k8s'],
            'postgresql': ['postgresql', 'postgres', 'psql'],
            'mongodb': ['mongodb', 'mongo'],
            'mysql': ['mysql'],
            'redis': ['redis'],
            'git': ['git', 'github', 'gitlab'],
        }
    
    def normalize_text(self, text: str) -> str:
        """Normalize text for matching."""
        import re
        text = text.lower().strip()
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text
    
    def exact_match(self, skill1: str, skill2: str) -> bool:
        """Check if two skills match exactly (after normalization)."""
        return self.normalize_text(skill1) == self.normalize_text(skill2)
    
    def synonym_match(self, skill1: str, skill2: str) -> bool:
        """Check if two skills are synonyms."""
        norm1 = self.normalize_text(skill1)
        norm2 = self.normalize_text(skill2)
        
        # Check if they're in the same synonym group
        for key, synonyms in self.synonyms.items():
            if norm1 in synonyms and norm2 in synonyms:
                return True
        
        return False
    
    def match_skills_hybrid(
        self,
        jd_skills: List[str],
        resume_skills: List[str]
    ) -> Dict:
        """
        Match skills using hybrid approach:
        1. Exact matching
        2. Synonym matching
        3. Semantic matching (if available)
        
        Returns comprehensive matching results.
        """
        exact_matches = []
        synonym_matches = []
        semantic_matches = []
        unmatched = []
        
        used_resume_skills = set()
        
        # Phase 1: Exact matching
        for jd_skill in jd_skills:
            found = False
            for resume_skill in resume_skills:
                if resume_skill in used_resume_skills:
                    continue
                if self.exact_match(jd_skill, resume_skill):
                    exact_matches.append({
                        'jd_skill': jd_skill,
                        'resume_skill': resume_skill,
                        'match_type': 'exact',
                        'confidence': 1.0
                    })
                    used_resume_skills.add(resume_skill)
                    found = True
                    break
            
            if not found:
                unmatched.append(jd_skill)
        
        # Phase 2: Synonym matching for unmatched skills
        remaining_unmatched = []
        for jd_skill in unmatched:
            found = False
            for resume_skill in resume_skills:
                if resume_skill in used_resume_skills:
                    continue
                if self.synonym_match(jd_skill, resume_skill):
                    synonym_matches.append({
                        'jd_skill': jd_skill,
                        'resume_skill': resume_skill,
                        'match_type': 'synonym',
                        'confidence': 0.95
                    })
                    used_resume_skills.add(resume_skill)
                    found = True
                    break
            
            if not found:
                remaining_unmatched.append(jd_skill)
        
        # Phase 3: Semantic matching for still unmatched skills
        if self.use_semantic and remaining_unmatched:
            available_resume_skills = [
                s for s in resume_skills if s not in used_resume_skills
            ]
            
            if available_resume_skills:
                semantic_results = self.semantic_matcher.match_skills_semantic(
                    jd_skills=remaining_unmatched,
                    resume_skills=available_resume_skills,
                    exact_match_threshold=0.80,
                    partial_match_threshold=0.60
                )
                
                # Add exact semantic matches
                for match in semantic_results['exact_matches']:
                    semantic_matches.append({
                        'jd_skill': match['jd_skill'],
                        'resume_skill': match['resume_skill'],
                        'match_type': 'semantic_strong',
                        'confidence': match['similarity']
                    })
                    used_resume_skills.add(match['resume_skill'])
                
                # Add partial semantic matches
                for match in semantic_results['partial_matches']:
                    semantic_matches.append({
                        'jd_skill': match['jd_skill'],
                        'resume_skill': match['resume_skill'],
                        'match_type': 'semantic_partial',
                        'confidence': match['similarity']
                    })
                    used_resume_skills.add(match['resume_skill'])
                
                # Update final unmatched
                final_unmatched = semantic_results['unmatched']
            else:
                final_unmatched = remaining_unmatched
        else:
            final_unmatched = remaining_unmatched
        
        # Combine all matches
        all_matches = exact_matches + synonym_matches + semantic_matches
        
        # Calculate statistics
        total_matched = len(all_matches)
        match_percentage = (total_matched / len(jd_skills) * 100) if jd_skills else 0
        
        # Find additional resume skills not matched
        matched_resume_skills = {m['resume_skill'] for m in all_matches}
        additional_skills = [s for s in resume_skills if s not in matched_resume_skills]
        
        return {
            'all_matches': all_matches,
            'exact_matches': exact_matches,
            'synonym_matches': synonym_matches,
            'semantic_matches': semantic_matches,
            'unmatched_jd_skills': final_unmatched,
            'additional_resume_skills': additional_skills,
            'statistics': {
                'total_jd_skills': len(jd_skills),
                'total_matched': total_matched,
                'match_percentage': round(match_percentage, 1),
                'exact_match_count': len(exact_matches),
                'synonym_match_count': len(synonym_matches),
                'semantic_match_count': len(semantic_matches),
                'unmatched_count': len(final_unmatched)
            }
        }
    
    def calculate_weighted_match_score(
        self,
        match_results: Dict,
        max_score: float = 40.0
    ) -> Dict:
        """
        Calculate weighted score based on match quality.
        
        Weights:
        - Exact match: 1.0
        - Synonym match: 0.95
        - Strong semantic match: 0.85
        - Partial semantic match: 0.65
        """
        matches = match_results['all_matches']
        total_jd_skills = match_results['statistics']['total_jd_skills']
        
        if total_jd_skills == 0:
            return {
                'weighted_score': max_score,
                'match_score': max_score,
                'breakdown': {}
            }
        
        # Calculate weighted matches
        weighted_sum = 0.0
        for match in matches:
            match_type = match['match_type']
            confidence = match['confidence']
            
            if match_type == 'exact':
                weight = 1.0
            elif match_type == 'synonym':
                weight = 0.95
            elif match_type == 'semantic_strong':
                weight = 0.85
            elif match_type == 'semantic_partial':
                weight = 0.65
            else:
                weight = confidence  # Use confidence directly
            
            weighted_sum += weight
        
        # Base score from weighted matches
        base_score = (weighted_sum / total_jd_skills) * max_score
        
        # Bonus for additional relevant skills (up to 10%)
        additional_skills = match_results['additional_resume_skills']
        additional_bonus = min(len(additional_skills) * 0.5, max_score * 0.1)
        
        total_score = min(base_score + additional_bonus, max_score)
        
        return {
            'weighted_score': round(total_score, 2),
            'base_score': round(base_score, 2),
            'additional_bonus': round(additional_bonus, 2),
            'breakdown': {
                'exact_matches': len(match_results['exact_matches']),
                'synonym_matches': len(match_results['synonym_matches']),
                'semantic_matches': len(match_results['semantic_matches']),
                'weighted_match_value': round(weighted_sum, 2),
                'max_possible': total_jd_skills
            }
        }


# ===========================
# CONVENIENCE FUNCTIONS
# ===========================

def match_skills_semantic(
    jd_skills: List[str],
    resume_skills: List[str],
    use_hybrid: bool = True
) -> Dict:
    """
    Convenience function for semantic skill matching.
    
    Args:
        jd_skills: Required skills from job description
        resume_skills: Skills found in resume
        use_hybrid: Use hybrid matching (exact + synonym + semantic)
    
    Returns:
        Match results dictionary
    """
    if use_hybrid:
        matcher = HybridMatcher(use_semantic=True)
        return matcher.match_skills_hybrid(jd_skills, resume_skills)
    else:
        if not SEMANTIC_AVAILABLE:
            raise ImportError("sentence-transformers required for semantic matching")
        matcher = SemanticMatcher()
        return matcher.match_skills_semantic(jd_skills, resume_skills)


def compute_resume_jd_fit(
    resume_text: str,
    jd_text: str
) -> float:
    """
    Compute overall semantic fit between resume and job description.
    
    Returns:
        Similarity score between 0 and 1
    """
    if not SEMANTIC_AVAILABLE:
        raise ImportError("sentence-transformers required for semantic matching")
    
    matcher = SemanticMatcher()
    return matcher.compute_overall_fit_score(jd_text, resume_text)

try:
    from docx import Document
    DOCX_SUPPORTED = True
except ImportError:
    DOCX_SUPPORTED = False


def extract_text_from_file(file_input, filename: str = None) -> str:
    """
    Extract text from a file. Accepts either a file path (str) or a file-like
    object (BytesIO). When a file-like object is given, `filename` is used to
    determine the file type.
    """
    import io

    # Handle file-like objects (BytesIO)
    if isinstance(file_input, (io.BytesIO, io.BufferedReader)):
        ext = os.path.splitext(filename or "")[1].lower() if filename else ".pdf"
        if ext == ".pdf":
            reader = PdfReader(file_input)
            return "\n".join([p.extract_text() or "" for p in reader.pages])
        elif ext == ".docx" and DOCX_SUPPORTED:
            doc = Document(file_input)
            return "\n".join([p.text for p in doc.paragraphs])
        else:
            file_input.seek(0)
            return file_input.read().decode("utf-8", errors="ignore")

    # Handle file path strings
    ext = os.path.splitext(file_input)[1].lower()

    if ext == ".pdf":
        reader = PdfReader(file_input)
        return "\n".join([p.extract_text() or "" for p in reader.pages])

    elif ext == ".docx" and DOCX_SUPPORTED:
        doc = Document(file_input)
        return "\n".join([p.text for p in doc.paragraphs])

    elif ext in [".txt", ".md"]:
        with open(file_input, "r", encoding="utf-8") as f:
            return f.read()

    else:
        raise ValueError("Unsupported file type")


def extract_keywords(text):
    doc = nlp(text)

    keywords = [
        token.text.lower()
        for token in doc
        if not token.is_stop
        and not token.is_punct
        and token.pos_ in ["NOUN", "PROPN"]
        and len(token.text) > 2
    ]

    return list(set(keywords))


# ===========================
# COMPREHENSIVE RESUME INSIGHTS
# ===========================

import re

# Common technical skills for extraction
_TECH_SKILLS_DB = {
    # Languages
    "python", "java", "javascript", "typescript", "c++", "c#", "ruby", "go",
    "rust", "swift", "kotlin", "php", "perl", "scala", "r", "matlab", "dart",
    "html", "css", "sql", "bash", "shell", "powershell", "lua", "haskell",
    # Frameworks & Libraries
    "react", "reactjs", "angular", "vue", "vuejs", "svelte", "nextjs",
    "next.js", "django", "flask", "fastapi", "spring", "springboot",
    "express", "expressjs", "nodejs", "node.js", "rails", "laravel",
    "asp.net", ".net", "flutter", "react native", "electron", "qt",
    # Data / ML / AI
    "tensorflow", "pytorch", "keras", "scikit-learn", "pandas", "numpy",
    "scipy", "matplotlib", "opencv", "nltk", "spacy", "huggingface",
    "transformers", "langchain", "openai", "llm", "deep learning",
    "machine learning", "neural network", "nlp", "computer vision",
    # Databases
    "mongodb", "mysql", "postgresql", "postgres", "sqlite", "oracle",
    "redis", "cassandra", "dynamodb", "firebase", "supabase", "neo4j",
    "elasticsearch", "mssql",
    # Cloud & DevOps
    "aws", "azure", "gcp", "google cloud", "docker", "kubernetes", "k8s",
    "terraform", "ansible", "jenkins", "circleci", "github actions",
    "gitlab ci", "nginx", "apache", "linux", "ci/cd", "devops",
    # Tools
    "git", "github", "gitlab", "jira", "confluence", "figma", "postman",
    "swagger", "graphql", "rest", "restful", "api", "grpc", "websocket",
    "kafka", "rabbitmq", "celery", "airflow",
    # Misc
    "agile", "scrum", "microservices", "serverless", "blockchain",
    "cybersecurity", "data engineering", "data science", "big data",
    "hadoop", "spark", "tableau", "power bi", "excel",
}

_DEGREE_PATTERNS = [
    (r"(?i)\b(?:ph\.?d\.?|doctor(?:ate)?)\b", "doctorate"),
    (r"(?i)\b(?:m\.?s\.?|m\.?tech|master(?:s|\'s)?)\b", "masters"),
    (r"(?i)\b(?:b\.?s\.?|b\.?e\.?|b\.?tech|bachelor(?:s|\'s)?)\b", "bachelors"),
    (r"(?i)\b(?:associate(?:s|\'s)?)\b", "associate"),
    (r"(?i)\b(?:diploma)\b", "diploma"),
]

_FIELD_PATTERNS = [
    (r"(?i)computer\s+science", "computer_science"),
    (r"(?i)information\s+technology", "information_technology"),
    (r"(?i)software\s+engineering", "software_engineering"),
    (r"(?i)electrical\s+engineering", "electrical_engineering"),
    (r"(?i)mechanical\s+engineering", "mechanical_engineering"),
    (r"(?i)data\s+science", "data_science"),
    (r"(?i)mathematics", "mathematics"),
    (r"(?i)physics", "physics"),
    (r"(?i)business\s+administration", "business_administration"),
    (r"(?i)\bmba\b", "business_administration"),
]

_CERT_PATTERNS = {
    "cloud": [
        r"(?i)aws\s+(?:certified|solutions?\s+architect|developer|sysops)",
        r"(?i)azure\s+(?:certified|fundamentals|administrator)",
        r"(?i)google\s+cloud\s+(?:certified|professional|associate)",
    ],
    "data": [
        r"(?i)(?:tensorflow|google)\s+(?:developer\s+)?certif",
        r"(?i)data\s+(?:science|analytics?)\s+certif",
        r"(?i)(?:ibm|coursera|udacity)\s+(?:data|ai|ml)\b",
    ],
    "security": [
        r"(?i)\b(?:cissp|ceh|comptia\s+security\+|oscp)\b",
    ],
    "development": [
        r"(?i)\b(?:oracle\s+certified|java\s+certified|scrum\s+master|pmp)\b",
    ],
}


def get_comprehensive_resume_insights(resume_text: str) -> Dict:
    """
    Extract comprehensive insights from resume text using NLP and regex.

    Returns dict with keys:
        technical_skills, experience, education, achievements,
        certifications, resume_quality_score
    """
    text = resume_text or ""
    text_lower = text.lower()

    # ── SKILLS EXTRACTION ──
    found_skills = []
    for skill in _TECH_SKILLS_DB:
        # word-boundary matching
        pattern = r"(?i)\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text):
            found_skills.append(skill)

    # Also pick up skills from SpaCy NER entities labelled ORG / PRODUCT
    try:
        doc = nlp(text[:5000])  # limit to first 5k chars for speed
        for ent in doc.ents:
            if ent.label_ in ("ORG", "PRODUCT") and len(ent.text) > 1:
                skill_lower = ent.text.lower().strip()
                if skill_lower in _TECH_SKILLS_DB and skill_lower not in found_skills:
                    found_skills.append(skill_lower)
    except Exception:
        pass

    # ── EXPERIENCE EXTRACTION ──
    import datetime as _dt

    _MONTH_MAP = {
        'jan': 1, 'january': 1, 'feb': 2, 'february': 2,
        'mar': 3, 'march': 3, 'apr': 4, 'april': 4,
        'may': 5, 'jun': 6, 'june': 6, 'jul': 7, 'july': 7,
        'aug': 8, 'august': 8, 'sep': 9, 'sept': 9, 'september': 9,
        'oct': 10, 'october': 10, 'nov': 11, 'november': 11,
        'dec': 12, 'december': 12,
    }
    _now = _dt.datetime.now()
    _current_year = _now.year
    _current_month = _now.month

    # Education keywords — lines containing these are NOT work experience
    _edu_keywords = [
        'b.tech', 'btech', 'b.e.', 'b.e', 'b.s.', 'b.s', 'b.sc',
        'm.tech', 'mtech', 'm.e.', 'm.e', 'm.s.', 'm.s', 'm.sc',
        'bachelor', 'master', 'ph.d', 'phd', 'doctorate',
        'university', 'college', 'institute', 'school', 'academy',
        'degree', 'diploma', 'education', 'graduated', 'graduation',
        'b.a.', 'b.a', 'm.a.', 'm.a', 'mba', 'b.com', 'm.com',
        'associate degree', 'high school', 'secondary', 'hsc', 'ssc',
        'cbse', 'icse', 'board', 'class x', 'class xii',
    ]

    def _is_education_line(line_text):
        """Check if a line is an education entry, not work experience."""
        lt = line_text.lower()
        return any(kw in lt for kw in _edu_keywords)

    total_months = 0
    has_current = False

    # Pattern 1: Month Year – Month Year  (e.g. "Jan 2022 – Mar 2023")
    _month_year_pattern = re.compile(
        r'([A-Za-z]+)\s*[\.,]?\s*(20\d{2}|19\d{2})'
        r'\s*[-–—to]+\s*'
        r'([A-Za-z]+)\s*[\.,]?\s*(20\d{2}|19\d{2})',
        re.IGNORECASE
    )
    # Pattern 1b: Month Year – Present/Current
    _month_year_present_pattern = re.compile(
        r'([A-Za-z]+)\s*[\.,]?\s*(20\d{2}|19\d{2})'
        r'\s*[-–—to]+\s*'
        r'(present|current|till\s*date|ongoing|now)',
        re.IGNORECASE
    )
    # Pattern 2: MM/YYYY – MM/YYYY  (e.g. "01/2022 – 03/2023")
    _numeric_date_pattern = re.compile(
        r'(\d{1,2})\s*/\s*(20\d{2}|19\d{2})'
        r'\s*[-–—to]+\s*'
        r'(\d{1,2})\s*/\s*(20\d{2}|19\d{2})',
    )
    # Pattern 2b: MM/YYYY – Present
    _numeric_date_present_pattern = re.compile(
        r'(\d{1,2})\s*/\s*(20\d{2}|19\d{2})'
        r'\s*[-–—to]+\s*'
        r'(present|current|till\s*date|ongoing|now)',
        re.IGNORECASE
    )
    # Pattern 3: Year – Year fallback  (e.g. "2019 – 2022")
    _year_only_pattern = re.compile(
        r'(20\d{2}|19\d{2})\s*[-–—]\s*(20\d{2}|19\d{2}|[Pp]resent|[Cc]urrent)',
    )

    matched_lines = set()  # track which lines we already extracted from

    for line in text.split('\n'):
        line_stripped = line.strip()
        if not line_stripped:
            continue
        # Skip education lines
        if _is_education_line(line_stripped):
            continue

        # Try month+year patterns first (most precise)
        for m in _month_year_present_pattern.finditer(line_stripped):
            month_name = m.group(1).lower().strip('.,')
            start_m = _MONTH_MAP.get(month_name)
            if not start_m:
                continue
            start_y = int(m.group(2))
            end_m = _current_month
            end_y = _current_year
            has_current = True
            duration = max((end_y - start_y) * 12 + (end_m - start_m), 0)
            total_months += duration
            matched_lines.add(line_stripped)

        for m in _month_year_pattern.finditer(line_stripped):
            if line_stripped in matched_lines:
                break
            start_name = m.group(1).lower().strip('.,')
            end_name = m.group(3).lower().strip('.,')
            start_m = _MONTH_MAP.get(start_name)
            end_m = _MONTH_MAP.get(end_name)
            if not start_m or not end_m:
                continue
            start_y = int(m.group(2))
            end_y = int(m.group(4))
            duration = max((end_y - start_y) * 12 + (end_m - start_m), 0)
            total_months += duration
            matched_lines.add(line_stripped)

        for m in _numeric_date_present_pattern.finditer(line_stripped):
            if line_stripped in matched_lines:
                break
            start_m = int(m.group(1))
            start_y = int(m.group(2))
            if not (1 <= start_m <= 12):
                continue
            end_m = _current_month
            end_y = _current_year
            has_current = True
            duration = max((end_y - start_y) * 12 + (end_m - start_m), 0)
            total_months += duration
            matched_lines.add(line_stripped)

        for m in _numeric_date_pattern.finditer(line_stripped):
            if line_stripped in matched_lines:
                break
            start_m = int(m.group(1))
            start_y = int(m.group(2))
            end_m = int(m.group(3))
            end_y = int(m.group(4))
            if not (1 <= start_m <= 12 and 1 <= end_m <= 12):
                continue
            duration = max((end_y - start_y) * 12 + (end_m - start_m), 0)
            total_months += duration
            matched_lines.add(line_stripped)

        # Fallback: year-only ranges (only if line not already matched)
        if line_stripped not in matched_lines:
            for m in _year_only_pattern.finditer(line_stripped):
                start_y = int(m.group(1))
                end_str = m.group(2)
                if end_str.lower() in ('present', 'current'):
                    end_y = _current_year
                    has_current = True
                    # Assume started in Jan of that year
                    duration = max((_current_year - start_y) * 12 + (_current_month - 1), 0)
                else:
                    end_y = int(end_str)
                    # Year-only: assume full years
                    duration = max((end_y - start_y) * 12, 0)
                total_months += duration
                matched_lines.add(line_stripped)

    total_years = round(total_months / 12, 1) if total_months > 0 else 0.0

    # Categorize experience level
    if total_years < 1:
        experience_level = "Fresher"
    elif total_years < 3:
        experience_level = "Junior"
    elif total_years < 6:
        experience_level = "Mid-level"
    else:
        experience_level = "Senior"

    # Count job-title-like lines (heuristic)
    title_keywords = [
        "engineer", "developer", "manager", "analyst", "designer",
        "architect", "intern", "lead", "consultant", "scientist",
        "director", "officer", "administrator", "coordinator",
    ]
    num_positions = 0
    for line in text.split("\n"):
        line_lower = line.lower().strip()
        if any(kw in line_lower for kw in title_keywords) and len(line_lower) < 80:
            num_positions += 1

    experience = {
        "total_years_experience": total_years,
        "total_months_experience": total_months,
        "experience_level": experience_level,
        "number_of_positions": min(num_positions, 15),  # cap at 15
        "has_current_role": has_current,
    }

    # ── EDUCATION EXTRACTION ──
    degree_level = None
    for pattern, level in _DEGREE_PATTERNS:
        if re.search(pattern, text):
            degree_level = level
            break

    field_of_study = None
    for pattern, field in _FIELD_PATTERNS:
        if re.search(pattern, text):
            field_of_study = field
            break

    gpa_match = re.search(r"(?i)(?:gpa|cgpa|grade)[:\s]*(\d+\.?\d*)\s*(?:/\s*(\d+))?", text)
    gpa = None
    if gpa_match:
        val = float(gpa_match.group(1))
        scale = float(gpa_match.group(2)) if gpa_match.group(2) else None
        if scale and scale == 10:
            gpa = round(val * 4 / 10, 2)  # normalise to 4.0 scale
        elif val <= 4.0:
            gpa = val
        elif val <= 10.0:
            gpa = round(val * 4 / 10, 2)

    education = {
        "has_degree": degree_level is not None,
        "degree_level": degree_level,
        "field_of_study": field_of_study,
        "gpa": gpa,
    }

    # ── ACHIEVEMENTS EXTRACTION ──
    quant_achievements = re.findall(
        r"(?i)(?:increased|decreased|improved|reduced|grew|boosted|saved|generated|achieved|delivered)"
        r"[^.]{5,80}\d+[%$kKmM]",
        text,
    )
    leadership_indicators = re.findall(
        r"(?i)(?:led|managed|mentored|supervised|coordinated|directed|spearheaded|headed)\s[^.]{5,80}",
        text,
    )
    impact_statements = re.findall(
        r"(?i)(?:resulting in|leading to|which led|enabling|responsible for)\s[^.]{5,80}",
        text,
    )

    achievements = {
        "quantifiable_achievements": quant_achievements[:15],
        "leadership_indicators": leadership_indicators[:10],
        "impact_statements": impact_statements[:10],
    }

    # ── CERTIFICATIONS ──
    certifications = {}
    for category, patterns in _CERT_PATTERNS.items():
        found = []
        for pat in patterns:
            matches = re.findall(pat, text)
            found.extend(matches)
        if found:
            certifications[category] = found

    # ── RESUME QUALITY SCORE ──
    word_count = len(text.split())
    has_contact = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
    has_links = bool(re.search(r"(?:linkedin|github|portfolio|http)", text_lower))
    section_headers_found = sum(
        1 for kw in ["education", "experience", "skills", "projects", "certifications"]
        if kw in text_lower
    )
    quality_score = min(100, (
        (min(word_count, 600) / 600) * 30 +
        (20 if has_contact else 0) +
        (10 if has_links else 0) +
        (section_headers_found / 5) * 20 +
        (min(len(found_skills), 10) / 10) * 20
    ))
    quality_label = (
        "Excellent" if quality_score >= 80 else
        "Good" if quality_score >= 60 else
        "Fair" if quality_score >= 40 else
        "Needs Improvement"
    )

    resume_quality_score = {
        "overall_quality": quality_label,
        "score": round(quality_score, 1),
        "word_count": word_count,
        "has_contact": has_contact,
        "has_links": has_links,
        "sections_found": section_headers_found,
    }

    return {
        "technical_skills": found_skills,
        "experience": experience,
        "education": education,
        "achievements": achievements,
        "certifications": certifications,
        "resume_quality_score": resume_quality_score,
    }



# ===========================
# TESTING
# ===========================

if __name__ == "__main__":

    # =====================
    # HARDCODED PATHS
    # =====================
    RESUME_PATH = "C:/Users/Asus/Desktop/resume.pdf"
    JD_PATH = "C:/Users/Asus/Desktop/jd.txt"

    if not SEMANTIC_AVAILABLE:
        print("sentence-transformers not installed.")
        exit()

    print("\nLoading Resume & JD...\n")

    resume_text = extract_text_from_file(r"C:\Users\Asus\Desktop\Areen_Deshpande_Resume.pdf")
    jd_text = extract_text_from_file(r"C:\Users\Asus\Desktop\test_js.pdf")

    print("Initializing Matcher...")
    matcher = HybridMatcher(use_semantic=True)

    print("\nComputing Overall Fit Score...")
    fit_score = matcher.semantic_matcher.compute_overall_fit_score(jd_text, resume_text)
    print(f"Overall Semantic Fit: {round(fit_score * 100, 2)}%")

    # VERY BASIC SKILL SPLIT (temporary)
    jd_skills = extract_keywords(jd_text)
    resume_skills = extract_keywords(resume_text)


    print("\nRunning Hybrid Skill Match...")
    results = matcher.match_skills_hybrid(jd_skills[:30], resume_skills[:30])

    print("\nSTATISTICS:")
    print(results['statistics'])

    print("\nTOP MATCHES:")
    for m in results['all_matches'][:10]:
        print(f"{m['match_type']} | {m['jd_skill']} -> {m['resume_skill']} | {m['confidence']:.2f}")

    score = matcher.calculate_weighted_match_score(results)
    print(f"\nWeighted Skill Score: {score['weighted_score']}/40")
    print("\nExtracted JD Skills:")
    print(jd_skills)

    print("\nExtracted Resume Skills:")
    print(resume_skills)

    print("\nDone.")
