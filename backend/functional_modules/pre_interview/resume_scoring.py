"""
Advanced Resume Scoring Engine with Semantic Matching
Combines traditional scoring with AI-powered semantic understanding
"""

from typing import Dict, List, Optional, Set, Tuple
from collections import defaultdict
import re
import math

# Import the enhanced resume module
from .resume_module import (
    extract_text_from_file,
    get_comprehensive_resume_insights
)

# Import semantic matching
try:
    from .resume_module import HybridMatcher, SemanticMatcher, SEMANTIC_AVAILABLE
    SEMANTIC_ENABLED = SEMANTIC_AVAILABLE
except ImportError:
    SEMANTIC_ENABLED = False
    print("Warning: Semantic matching not available. Install sentence-transformers for better accuracy.")


# ===========================
# ADVANCED SKILLS MATCHING WITH SEMANTIC
# ===========================

class SkillsMatcherSemantic:
    """
    Advanced skills matching combining exact, synonym, and semantic matching.
    """
    
    def __init__(self, use_semantic: bool = True):
        """
        Initialize skills matcher.
        
        Args:
            use_semantic: Use semantic matching (requires sentence-transformers)
        """
        self.use_semantic = use_semantic and SEMANTIC_ENABLED
        
        if self.use_semantic:
            self.hybrid_matcher = HybridMatcher(use_semantic=True)
            print("[OK] Semantic matching enabled (AI-powered)")
        else:
            self.hybrid_matcher = None
            if use_semantic:
                print("[WARN] Semantic matching disabled (sentence-transformers not installed)")
            print("[INFO] Using exact + synonym matching only")
    
    def calculate_skills_match_score(
        self,
        jd_skills: List[str],
        candidate_skills: List[str],
        max_score: float = 40.0
    ) -> Dict[str, any]:
        """
        Calculate comprehensive skills match score with semantic understanding.
        
        Returns:
            - match_score: Points earned (0 to max_score)
            - matched_skills: List of matched skills with match type
            - missing_skills: List of JD skills not found
            - additional_skills: Candidate skills not in JD
            - match_percentage: Percentage of JD skills matched
            - match_quality: Breakdown by match type (exact, synonym, semantic)
        """
        
        if not jd_skills:
            return {
                'match_score': max_score,
                'matched_skills': [],
                'missing_skills': [],
                'additional_skills': candidate_skills,
                'match_percentage': 100.0,
                'match_quality': {},
                'semantic_used': False
            }
        
        if not candidate_skills:
            return {
                'match_score': 0.0,
                'matched_skills': [],
                'missing_skills': jd_skills,
                'additional_skills': [],
                'match_percentage': 0.0,
                'match_quality': {},
                'semantic_used': False
            }
        
        # Use hybrid matching if semantic is available
        if self.use_semantic and self.hybrid_matcher:
            match_results = self.hybrid_matcher.match_skills_hybrid(
                jd_skills=jd_skills,
                resume_skills=candidate_skills
            )
            
            score_results = self.hybrid_matcher.calculate_weighted_match_score(
                match_results=match_results,
                max_score=max_score
            )
            
            return {
                'match_score': score_results['weighted_score'],
                'matched_skills': match_results['all_matches'],
                'missing_skills': match_results['unmatched_jd_skills'],
                'additional_skills': match_results['additional_resume_skills'],
                'match_percentage': match_results['statistics']['match_percentage'],
                'match_quality': {
                    'exact_matches': len(match_results['exact_matches']),
                    'synonym_matches': len(match_results['synonym_matches']),
                    'semantic_matches': len(match_results['semantic_matches']),
                    'total_matched': match_results['statistics']['total_matched']
                },
                'semantic_used': True,
                'score_breakdown': score_results['breakdown']
            }
        
        else:
            # Fallback to basic matching
            return self._basic_matching(jd_skills, candidate_skills, max_score)
    
    def _basic_matching(
        self,
        jd_skills: List[str],
        candidate_skills: List[str],
        max_score: float
    ) -> Dict:
        """
        Basic exact + synonym matching (fallback when semantic unavailable).
        """
        # Simple synonym dictionary
        synonyms = {
            'javascript': ['javascript', 'js'],
            'python': ['python', 'py'],
            'typescript': ['typescript', 'ts'],
            'kubernetes': ['kubernetes', 'k8s'],
            'postgresql': ['postgresql', 'postgres'],
        }
        
        def normalize(text):
            return text.lower().strip()
        
        def find_match(jd_skill, candidates):
            jd_norm = normalize(jd_skill)
            
            # Check exact match
            for cand in candidates:
                if normalize(cand) == jd_norm:
                    return cand, 'exact', 1.0
            
            # Check synonyms
            for base, syns in synonyms.items():
                if jd_norm in syns:
                    for cand in candidates:
                        if normalize(cand) in syns:
                            return cand, 'synonym', 0.95
            
            return None, None, 0.0
        
        matched = []
        missing = []
        used_candidates = set()
        
        for jd_skill in jd_skills:
            match, match_type, conf = find_match(jd_skill, candidate_skills)
            if match and match not in used_candidates:
                matched.append({
                    'jd_skill': jd_skill,
                    'resume_skill': match,
                    'match_type': match_type,
                    'confidence': conf
                })
                used_candidates.add(match)
            else:
                missing.append(jd_skill)
        
        # Calculate score
        weighted_sum = sum(m['confidence'] for m in matched)
        base_score = (weighted_sum / len(jd_skills)) * max_score
        
        additional = [s for s in candidate_skills if s not in used_candidates]
        bonus = min(len(additional) * 0.5, max_score * 0.1)
        
        total_score = min(base_score + bonus, max_score)
        match_pct = (len(matched) / len(jd_skills)) * 100
        
        return {
            'match_score': round(total_score, 2),
            'matched_skills': matched,
            'missing_skills': missing,
            'additional_skills': additional,
            'match_percentage': round(match_pct, 1),
            'match_quality': {
                'exact_matches': len([m for m in matched if m['match_type'] == 'exact']),
                'synonym_matches': len([m for m in matched if m['match_type'] == 'synonym']),
                'semantic_matches': 0,
                'total_matched': len(matched)
            },
            'semantic_used': False
        }


# ===========================
# EXPERIENCE SCORING (unchanged)
# ===========================

class ExperienceScorer:
    """Experience scoring logic."""
    
    @classmethod
    def calculate_experience_score(
        cls,
        experience_data: Dict,
        required_years: Optional[int] = None,
        max_score: float = 25.0
    ) -> Dict[str, any]:
        """Calculate experience score."""
        
        years = experience_data.get('total_years_experience', 0)
        num_positions = experience_data.get('number_of_positions', 0)
        has_current = experience_data.get('has_current_role', False)
        
        if required_years:
            if years >= required_years:
                base_score = max_score * 0.8
                excess = min(years - required_years, 5)
                bonus = (excess / 5) * (max_score * 0.2)
                years_score = base_score + bonus
            else:
                years_score = (years / required_years) * max_score * 0.8
        else:
            years_score = cls._score_years_general(years, max_score)
        
        position_bonus = min(num_positions * 0.3, max_score * 0.1)
        employment_bonus = max_score * 0.05 if has_current else 0
        
        total_score = min(years_score + position_bonus + employment_bonus, max_score)
        
        return {
            'experience_score': round(total_score, 2),
            'years_of_experience': years,
            'meets_requirement': years >= required_years if required_years else True,
            'num_positions': num_positions,
            'currently_employed': has_current,
            'breakdown': {
                'years_score': round(years_score, 2),
                'position_bonus': round(position_bonus, 2),
                'employment_bonus': round(employment_bonus, 2)
            }
        }
    
    @staticmethod
    def _score_years_general(years: float, max_score: float) -> float:
        """Score years of experience on a curve."""
        if years >= 10:
            return max_score
        elif years >= 7:
            return max_score * 0.9
        elif years >= 5:
            return max_score * 0.8
        elif years >= 3:
            return max_score * 0.65
        elif years >= 1:
            return max_score * 0.45
        else:
            return max_score * 0.2


# ===========================
# EDUCATION SCORING (unchanged)
# ===========================

class EducationScorer:
    """Education scoring logic."""
    
    DEGREE_SCORES = {
        'doctorate': 1.0,
        'masters': 0.85,
        'bachelors': 0.7,
        'associate': 0.5,
        'diploma': 0.3
    }
    
    @classmethod
    def calculate_education_score(
        cls,
        education_data: Dict,
        required_degree: Optional[str] = None,
        preferred_field: Optional[str] = None,
        max_score: float = 20.0
    ) -> Dict[str, any]:
        """Calculate education score."""
        
        degree_level = education_data.get('degree_level')
        field = education_data.get('field_of_study')
        gpa = education_data.get('gpa')
        has_degree = education_data.get('has_degree', False)
        
        if not has_degree:
            return {
                'education_score': max_score * 0.3,
                'has_degree': False,
                'meets_requirement': False
            }
        
        degree_multiplier = cls.DEGREE_SCORES.get(degree_level, 0.5)
        base_score = max_score * degree_multiplier
        
        field_bonus = 0
        if field and preferred_field:
            if field == preferred_field:
                field_bonus = max_score * 0.15
            elif field == 'computer_science':
                field_bonus = max_score * 0.1
        elif field and field == 'computer_science':
            field_bonus = max_score * 0.1
        
        gpa_bonus = 0
        if gpa:
            if gpa >= 3.7:
                gpa_bonus = max_score * 0.1
            elif gpa >= 3.3:
                gpa_bonus = max_score * 0.05
        
        total_score = min(base_score + field_bonus + gpa_bonus, max_score)
        
        meets_req = True
        if required_degree:
            degree_hierarchy = ['diploma', 'associate', 'bachelors', 'masters', 'doctorate']
            if degree_level in degree_hierarchy and required_degree in degree_hierarchy:
                meets_req = degree_hierarchy.index(degree_level) >= degree_hierarchy.index(required_degree)
        
        return {
            'education_score': round(total_score, 2),
            'degree_level': degree_level,
            'field_of_study': field,
            'gpa': gpa,
            'meets_requirement': meets_req,
            'breakdown': {
                'base_score': round(base_score, 2),
                'field_bonus': round(field_bonus, 2),
                'gpa_bonus': round(gpa_bonus, 2)
            }
        }


# ===========================
# ACHIEVEMENTS SCORING (unchanged)
# ===========================

class AchievementScorer:
    """Achievements and impact scoring."""
    
    @classmethod
    def calculate_achievement_score(
        cls,
        achievements_data: Dict,
        max_score: float = 15.0
    ) -> Dict[str, any]:
        """Score based on achievements and impact."""
        
        quantifiable = achievements_data.get('quantifiable_achievements', [])
        leadership = achievements_data.get('leadership_indicators', [])
        impact = achievements_data.get('impact_statements', [])
        
        quant_score = min(len(quantifiable) / 10 * (max_score * 0.5), max_score * 0.5)
        leadership_score = min(len(leadership) / 5 * (max_score * 0.3), max_score * 0.3)
        impact_score = min(len(impact) / 8 * (max_score * 0.2), max_score * 0.2)
        
        total_score = quant_score + leadership_score + impact_score
        
        return {
            'achievement_score': round(total_score, 2),
            'num_quantifiable': len(quantifiable),
            'num_leadership': len(leadership),
            'num_impact_statements': len(impact),
            'breakdown': {
                'quantifiable_score': round(quant_score, 2),
                'leadership_score': round(leadership_score, 2),
                'impact_score': round(impact_score, 2)
            }
        }


# ===========================
# SEMANTIC OVERALL FIT (NEW!)
# ===========================

class SemanticFitScorer:
    """
    Additional semantic fit scoring between resume and JD.
    """
    
    def __init__(self):
        self.use_semantic = SEMANTIC_ENABLED
        if self.use_semantic:
            self.semantic_matcher = SemanticMatcher()
    
    def calculate_semantic_fit(
        self,
        resume_text: str,
        jd_text: str,
        max_bonus: float = 5.0
    ) -> Dict:
        """
        Calculate overall semantic fit bonus.
        
        Args:
            resume_text: Full resume text
            jd_text: Job description text
            max_bonus: Maximum bonus points (default 5)
        
        Returns:
            Semantic fit results with bonus score
        """
        if not self.use_semantic:
            return {
                'semantic_fit_score': 0.0,
                'overall_similarity': 0.0,
                'enabled': False
            }
        
        try:
            # Compute overall similarity
            similarity = self.semantic_matcher.compute_overall_fit_score(
                jd_full_text=jd_text,
                resume_full_text=resume_text
            )
            
            # Convert to bonus score
            bonus_score = similarity * max_bonus
            
            return {
                'semantic_fit_score': round(bonus_score, 2),
                'overall_similarity': round(similarity, 3),
                'enabled': True,
                'interpretation': self._interpret_similarity(similarity)
            }
        except Exception as e:
            print(f"Warning: Semantic fit calculation failed: {e}")
            return {
                'semantic_fit_score': 0.0,
                'overall_similarity': 0.0,
                'enabled': False,
                'error': str(e)
            }
    
    @staticmethod
    def _interpret_similarity(score: float) -> str:
        """Interpret similarity score."""
        if score >= 0.75:
            return "Excellent overall fit"
        elif score >= 0.60:
            return "Good overall fit"
        elif score >= 0.45:
            return "Moderate fit"
        elif score >= 0.30:
            return "Weak fit"
        else:
            return "Poor fit"


# ===========================
# MAIN SCORING PIPELINE WITH SEMANTIC
# ===========================

def score_resume_semantic(
    resume_file,
    filename: str,
    jd_skills: List[str],
    jd_text: Optional[str] = None,
    required_years: Optional[int] = None,
    required_degree: Optional[str] = None,
    preferred_field: Optional[str] = None,
    scoring_weights: Optional[Dict[str, float]] = None,
    use_semantic: bool = True
) -> Dict:
    """
    Main resume scoring pipeline with semantic matching.
    
    Args:
        resume_file: File object
        filename: Name of the file
        jd_skills: List of required skills from job description
        jd_text: Full job description text (for semantic fit analysis)
        required_years: Minimum years of experience required
        required_degree: Minimum degree required
        preferred_field: Preferred field of study
        scoring_weights: Custom weights for each component
        use_semantic: Enable semantic matching (requires sentence-transformers)
        
    Returns:
        Comprehensive scoring report with semantic insights
    """
    
    # Default scoring weights
    if not scoring_weights:
        scoring_weights = {
            'skills': 40.0,
            'experience': 25.0,
            'education': 20.0,
            'achievements': 15.0
        }
    
    # Validate weights
    total_weight = sum(scoring_weights.values())
    if abs(total_weight - 100) > 0.01:
        raise ValueError(f"Scoring weights must sum to 100, got {total_weight}")
    
    # STEP 1: Extract text from resume
    resume_text = extract_text_from_file(resume_file, filename)
    
    if resume_text.startswith("Error"):
        return {
            'error': resume_text,
            'total_score': 0,
            'max_score': 100
        }
    
    # STEP 2: Get comprehensive insights
    insights = get_comprehensive_resume_insights(resume_text)
    
    # STEP 3: Calculate component scores
    
    # Skills scoring with semantic matching
    skills_matcher = SkillsMatcherSemantic(use_semantic=use_semantic)
    skills_result = skills_matcher.calculate_skills_match_score(
        jd_skills=jd_skills,
        candidate_skills=insights['technical_skills'],
        max_score=scoring_weights['skills']
    )
    
    # Experience scoring
    experience_result = ExperienceScorer.calculate_experience_score(
        experience_data=insights['experience'],
        required_years=required_years,
        max_score=scoring_weights['experience']
    )
    
    # Education scoring
    education_result = EducationScorer.calculate_education_score(
        education_data=insights['education'],
        required_degree=required_degree,
        preferred_field=preferred_field,
        max_score=scoring_weights['education']
    )
    
    # Achievements scoring
    achievement_result = AchievementScorer.calculate_achievement_score(
        achievements_data=insights['achievements'],
        max_score=scoring_weights['achievements']
    )
    
    # STEP 4: Calculate base total score
    base_total_score = (
        skills_result['match_score'] +
        experience_result['experience_score'] +
        education_result['education_score'] +
        achievement_result['achievement_score']
    )
    
    # STEP 5: Calculate semantic fit bonus (if JD text provided)
    semantic_fit_result = {'enabled': False, 'semantic_fit_score': 0.0}
    if jd_text and use_semantic and SEMANTIC_ENABLED:
        semantic_scorer = SemanticFitScorer()
        semantic_fit_result = semantic_scorer.calculate_semantic_fit(
            resume_text=resume_text,
            jd_text=jd_text,
            max_bonus=5.0
        )
    
    # STEP 6: Calculate final total with bonus
    total_score = min(
        base_total_score + semantic_fit_result.get('semantic_fit_score', 0),
        105.0  # Allow up to 105 with semantic bonus
    )
    
    # STEP 7: Generate recommendation
    recommendation = generate_recommendation(
        total_score,
        skills_result,
        experience_result,
        education_result
    )
    
    # STEP 8: Compile final result
    return {
        'total_score': round(total_score, 2),
        'base_score': round(base_total_score, 2),
        'max_score': 100.0,
        'percentage': round((base_total_score / 100) * 100, 1),
        'recommendation': recommendation,
        
        # Component scores
        'skills': skills_result,
        'experience': experience_result,
        'education': education_result,
        'achievements': achievement_result,
        'semantic_fit': semantic_fit_result,
        
        # Full insights
        'insights': insights,
        
        # Summary
        'summary': {
            'top_skills': insights['technical_skills'][:10],
            'years_experience': insights['experience']['total_years_experience'],
            'experience_level': insights['experience'].get('experience_level', 'Unknown'),
            'degree': insights['education']['degree_level'],
            'certifications': sum(len(v) for v in insights['certifications'].values()),
            'resume_quality': insights['resume_quality_score']['overall_quality'],
            'semantic_enabled': use_semantic and SEMANTIC_ENABLED
        }
    }


def generate_recommendation(
    total_score: float,
    skills_result: Dict,
    experience_result: Dict,
    education_result: Dict
) -> Dict[str, any]:
    """Generate hiring recommendation based on scores."""
    
    if total_score >= 85:
        decision = "Strong Hire"
        priority = "High"
    elif total_score >= 70:
        decision = "Hire"
        priority = "Medium-High"
    elif total_score >= 55:
        decision = "Consider"
        priority = "Medium"
    elif total_score >= 40:
        decision = "Maybe"
        priority = "Low-Medium"
    else:
        decision = "Pass"
        priority = "Low"
    
    strengths = []
    weaknesses = []
    
    if skills_result['match_percentage'] >= 80:
        strengths.append("Excellent skills match")
    elif skills_result['match_percentage'] < 50:
        weaknesses.append(f"Skills gap - only {skills_result['match_percentage']}% match")
    
    if experience_result['meets_requirement']:
        strengths.append("Meets experience requirement")
    else:
        weaknesses.append("Below required experience level")
    
    if education_result.get('meets_requirement'):
        strengths.append("Meets education requirement")
    else:
        weaknesses.append("Below required education level")
    
    notes = []
    if skills_result.get('missing_skills'):
        notes.append(f"Missing {len(skills_result['missing_skills'])} required skills")
    if skills_result.get('additional_skills'):
        notes.append(f"Has {len(skills_result['additional_skills'])} additional relevant skills")
    if skills_result.get('semantic_used'):
        notes.append("AI-powered semantic matching used for better accuracy")
    
    return {
        'decision': decision,
        'priority': priority,
        'strengths': strengths,
        'weaknesses': weaknesses,
        'notes': notes,
        'interview_recommended': total_score >= 55
    }


# For backward compatibility
score_resume = score_resume_semantic


# ===========================
# BATCH SCORING WITH SEMANTIC
# ===========================

def score_multiple_resumes(
    resumes: List[Tuple[any, str]],
    jd_skills: List[str],
    jd_text: Optional[str] = None,
    use_semantic: bool = True,
    **kwargs
) -> List[Dict]:
    """
    Score multiple resumes with semantic matching.
    """
    results = []
    
    for resume_file, filename in resumes:
        try:
            result = score_resume_semantic(
                resume_file, 
                filename, 
                jd_skills,
                jd_text=jd_text,
                use_semantic=use_semantic,
                **kwargs
            )
            result['filename'] = filename
            results.append(result)
        except Exception as e:
            results.append({
                'filename': filename,
                'error': str(e),
                'total_score': 0
            })
    
    # Sort by total score
    results.sort(key=lambda x: x.get('total_score', 0), reverse=True)
    
    for i, result in enumerate(results, 1):
        result['rank'] = i
    
    return results


# ===========================
# MAIN TEST
# ===========================

if __name__ == "__main__":
    print("="*70)
    print("SEMANTIC RESUME SCORING TEST")
    print("="*70)
    print(f"\nSemantic Matching: {'ENABLED' if SEMANTIC_ENABLED else 'DISABLED'}")
    
    if SEMANTIC_ENABLED:
        print("\nRunning with AI-powered semantic matching...")
    else:
        print("\nRunning with traditional matching only.")
        print("Install sentence-transformers for semantic matching:")
        print("  pip install sentence-transformers")
    
    print("\n" + "="*70)