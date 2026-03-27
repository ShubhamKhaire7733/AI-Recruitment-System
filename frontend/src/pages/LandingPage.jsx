import { Link } from "react-router-dom";
import ThemeToggle from "../components/ThemeToggle";
import "./LandingPage.css";

export default function LandingPage() {
  return (
    <div className="lp-root">
      {/* ── Navbar ── */}
      <nav className="lp-nav">
        <div className="lp-logo">
          <div className="lp-logo-icon">Ai</div>
          <span className="lp-logo-text">AiCruiter</span>
        </div>
        <div className="lp-nav-actions">
          <ThemeToggle />
          <Link to="/login" className="lp-nav-link">Sign in</Link>
          <Link to="/signup" className="lp-nav-btn">Get Started</Link>
        </div>
      </nav>

      {/* ── Hero ── */}
      <header className="lp-hero">
        <span className="lp-badge">
          <span className="lp-badge-dot" />
          AI-Powered Recruitment Suite
        </span>

        <h1>
          Turn bulk resumes into{" "}
          <span className="lp-gradient-text">hiring decisions</span>
        </h1>

        <p className="lp-hero-subtitle">
          Upload resumes in bulk and let AiCruiter handle the rest — from deep
          resume analysis and automated interviews to candidate evaluation and
          final results delivered straight to HR.
        </p>

        <div className="lp-hero-actions">
          <Link to="/signup" className="lp-primary-btn">
            Get Started Free →
          </Link>
          <Link to="/login" className="lp-secondary-btn">
            I already have an account
          </Link>
        </div>
      </header>

      {/* ── Stats ── */}
      <section className="lp-stats">
        <div className="lp-stat">
          <div className="lp-stat-number">4</div>
          <div className="lp-stat-label">Pipeline Stages</div>
        </div>
        <div className="lp-stat">
          <div className="lp-stat-number">100+</div>
          <div className="lp-stat-label">Resumes Per Batch</div>
        </div>
        <div className="lp-stat">
          <div className="lp-stat-number">AI</div>
          <div className="lp-stat-label">Driven Interviews</div>
        </div>
        <div className="lp-stat">
          <div className="lp-stat-number">Real‑time</div>
          <div className="lp-stat-label">Candidate Ranking</div>
        </div>
      </section>

      {/* ── Pipeline Section ── */}
      <section className="lp-section">
        <div className="lp-section-header">
          <h2>End-to-end AiCruiter pipeline</h2>
          <p>
            Everything you need to streamline your recruitment process from
            start to finish.
          </p>
        </div>

        <div className="lp-pipeline">
          <div className="lp-card">
            <div className="lp-card-step">1</div>
            <h3>Upload resumes in bulk</h3>
            <p>
              HR teams or recruiters upload multiple candidate resumes at once.
              AiCruiter ingests them and prepares them for analysis.
            </p>
          </div>

          <div className="lp-card">
            <div className="lp-card-step">2</div>
            <h3>Smart resume analysis</h3>
            <p>
              Each resume is parsed, scored, and ranked based on semantic skill
              matching, experience, education, and achievements.
            </p>
          </div>

          <div className="lp-card">
            <div className="lp-card-step">3</div>
            <h3>Interviews scheduled & taken</h3>
            <p>
              Based on the analysis, AiCruiter schedules and conducts AI-driven
              interviews tailored to each candidate&apos;s background.
            </p>
          </div>

          <div className="lp-card">
            <div className="lp-card-step">4</div>
            <h3>Results delivered to HR</h3>
            <p>
              Post-interview, candidates are evaluated, ranked, and a
              comprehensive report is delivered to the HR dashboard.
            </p>
          </div>
        </div>
      </section>

      {/* ── Features Section ── */}
      <section className="lp-section">
        <div className="lp-section-header">
          <h2>Why AiCruiter?</h2>
          <p>
            Built for modern recruitment teams who need speed, accuracy, and
            fairness.
          </p>
        </div>

        <div className="lp-features">
          <div className="lp-feature">
            <div className="lp-feature-icon">🧠</div>
            <h3>Semantic Skill Matching</h3>
            <p>
              Goes beyond keywords — understands the meaning behind skills using
              sentence-transformer embeddings.
            </p>
          </div>

          <div className="lp-feature">
            <div className="lp-feature-icon">🎯</div>
            <h3>AI-Generated Detection</h3>
            <p>
              Detects AI-written resumes using perplexity and burstiness analysis
              to ensure authenticity.
            </p>
          </div>

          <div className="lp-feature">
            <div className="lp-feature-icon">🎙️</div>
            <h3>Automated Interviews</h3>
            <p>
              Conducts live AI-driven interviews with dynamic question generation
              and real-time transcription.
            </p>
          </div>

          <div className="lp-feature">
            <div className="lp-feature-icon">📊</div>
            <h3>Comprehensive Scoring</h3>
            <p>
              Multi-dimensional scoring across skills, experience, education,
              and interview performance.
            </p>
          </div>

          <div className="lp-feature">
            <div className="lp-feature-icon">📄</div>
            <h3>PDF Reports</h3>
            <p>
              Auto-generated detailed reports for each candidate covering every
              stage of the evaluation pipeline.
            </p>
          </div>

          <div className="lp-feature">
            <div className="lp-feature-icon">⚡</div>
            <h3>Bulk Processing</h3>
            <p>
              Process hundreds of resumes concurrently with our optimized
              pipeline — no manual effort needed.
            </p>
          </div>
        </div>
      </section>

      {/* ── CTA ── */}
      <section className="lp-cta">
        <h2>Ready to transform your hiring?</h2>
        <p>
          AiCruiter is a full-fledged AI recruitment platform that automates
          everything from resume intake to final candidate ranking.
        </p>
        <Link to="/signup" className="lp-primary-btn">
          Start Recruiting with AI →
        </Link>
      </section>

      {/* ── Footer ── */}
      <footer className="lp-footer">
        © 2026 AiCruiter — AI-Powered Recruitment Platform. Built as a BE
        Final Year Project.
      </footer>
    </div>
  );
}
