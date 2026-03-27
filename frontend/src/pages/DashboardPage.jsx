import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import ThemeToggle from "../components/ThemeToggle";
import api from "../config/axios";
import "./Dashboard.css";

export default function DashboardPage() {
    const { user, logout } = useAuth();
    const navigate = useNavigate();
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    useEffect(() => {
        fetchDashboard();
    }, []);

    const fetchDashboard = async () => {
        try {
            setLoading(true);
            const res = await api.get("/api/jobs/dashboard-stats");
            setData(res.data);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to load dashboard");
        } finally {
            setLoading(false);
        }
    };

    const handleLogout = () => {
        logout();
        navigate("/");
    };

    const stats = data?.stats || {};
    const funnel = data?.funnel || {};
    const recentInterviews = data?.recent_interviews || [];
    const topSkills = data?.top_skills || [];
    const skillScores = data?.skill_scores || [];
    const jobs = data?.jobs || [];

    // Funnel max for bar widths
    const funnelMax = Math.max(
        funnel.applicants || 0,
        funnel.interview_invited || 0,
        funnel.interview_completed || 0,
        funnel.ai_evaluated || 0,
        funnel.shortlisted || 0,
        1
    );

    const funnelStages = [
        { label: "Total Applicants", key: "applicants", color: "#6366f1" },
        { label: "Interview Invited", key: "interview_invited", color: "#818cf8" },
        { label: "Interview Completed", key: "interview_completed", color: "#a78bfa" },
        { label: "AI Evaluated", key: "ai_evaluated", color: "#c084fc" },
        { label: "Shortlisted", key: "shortlisted", color: "#22c55e" },
    ];

    const getRecBadgeClass = (rec) => {
        if (!rec) return "rec-none";
        const r = rec.toLowerCase();
        if (r === "strong hire") return "rec-strong-hire";
        if (r === "hire") return "rec-hire";
        if (r === "consider") return "rec-consider";
        if (r === "pass") return "rec-pass";
        return "rec-none";
    };

    return (
        <div className="dash-root">
            {/* ── Nav ── */}
            <nav className="dash-nav">
                <div className="dash-nav-left">
                    <Link to="/dashboard" className="dash-nav-logo">
                        <div className="dash-nav-logo-icon">Ai</div>
                        <span className="dash-nav-logo-text">AiCruiter</span>
                    </Link>
                    <div className="dash-nav-links">
                        <Link to="/dashboard" className="dash-nav-link active">Dashboard</Link>
                    </div>
                </div>
                <div className="dash-nav-right">
                    <ThemeToggle />
                    <div className="dash-user-badge">
                        <span className="dash-user-avatar">
                            {(user?.name || user?.email || "U").charAt(0).toUpperCase()}
                        </span>
                        {user?.name || user?.email || "User"}
                    </div>
                    <button className="dash-logout-btn" onClick={handleLogout}>
                        Logout
                    </button>
                </div>
            </nav>

            {/* ── Content ── */}
            <div className="dash-container">

                {/* Dashboard Header */}
                <div className="dash-page-header">
                    <div>
                        <h1>Hiring Dashboard</h1>
                        <p className="dash-header-desc">
                            Track your recruitment pipeline, monitor AI interview performance, and make data-driven hiring decisions.
                        </p>
                    </div>
                    <div className="dash-header-actions">
                        <Link to="/jobs/new" className="dash-btn-primary">+ Create Job</Link>
                    </div>
                </div>

                {error && <div className="dash-error">{error}</div>}

                {loading ? (
                    /* ── Loading Skeleton ── */
                    <div className="hd-skeleton-wrap">
                        <div className="hd-skeleton-stats">
                            {[...Array(6)].map((_, i) => (
                                <div key={i} className="hd-skeleton-card shimmer" />
                            ))}
                        </div>
                        <div className="hd-skeleton-row">
                            <div className="hd-skeleton-block shimmer" />
                            <div className="hd-skeleton-block shimmer" />
                        </div>
                    </div>
                ) : data && stats.total_jobs === 0 ? (
                    /* ── Empty State ── */
                    <div className="dash-empty">
                        <div className="dash-empty-icon">
                            <svg width="80" height="80" fill="none" viewBox="0 0 80 80">
                                <rect x="8" y="16" width="64" height="48" rx="8" stroke="#6366f1" strokeWidth="2" opacity="0.4"/>
                                <path d="M24 36h32M24 44h20" stroke="#818cf8" strokeWidth="2" strokeLinecap="round"/>
                                <circle cx="60" cy="20" r="12" fill="#6366f1" opacity="0.2"/>
                                <path d="M56 20l3 3 5-5" stroke="#818cf8" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                            </svg>
                        </div>
                        <h2>No jobs yet</h2>
                        <p>Create a job description and upload resumes to get started with AI-powered hiring.</p>
                        <Link to="/jobs/new" className="dash-btn-primary" style={{ marginTop: "1.5rem" }}>
                            + Create Your First Job
                        </Link>
                    </div>
                ) : data && (
                    <>
                        {/* ═══ SECTION 1: Stats Cards ═══ */}
                        <div className="hd-stats-grid">
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(99,102,241,0.15)", color: "#818cf8" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="18" rx="3"/><path d="M8 7h8M8 11h5"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.total_jobs}</span>
                                    <span className="hd-stat-label">Total Jobs</span>
                                </div>
                            </div>
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(59,130,246,0.15)", color: "#60a5fa" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.total_applicants}</span>
                                    <span className="hd-stat-label">Total Applicants</span>
                                </div>
                            </div>
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(168,85,247,0.15)", color: "#c084fc" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="3"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.interviews_scheduled}</span>
                                    <span className="hd-stat-label">Interviews Scheduled</span>
                                </div>
                            </div>
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(34,197,94,0.15)", color: "#4ade80" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.interviews_completed}</span>
                                    <span className="hd-stat-label">Completed Interviews</span>
                                </div>
                            </div>
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(250,204,21,0.15)", color: "#facc15" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.shortlisted}</span>
                                    <span className="hd-stat-label">Shortlisted</span>
                                </div>
                            </div>
                            <div className="hd-stat-card">
                                <div className="hd-stat-icon" style={{ background: "rgba(236,72,153,0.15)", color: "#f472b6" }}>
                                    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24"><path d="M12 20V10M18 20V4M6 20v-4"/></svg>
                                </div>
                                <div className="hd-stat-info">
                                    <span className="hd-stat-value">{stats.avg_ai_score}%</span>
                                    <span className="hd-stat-label">Avg AI Score</span>
                                </div>
                            </div>
                        </div>

                        {/* ═══ SECTION 2: Hiring Funnel ═══ */}
                        <div className="hd-section-card hd-funnel-section">
                            <h2 className="hd-section-title">Hiring Funnel</h2>
                            <p className="hd-section-subtitle">Candidate pipeline from application to selection</p>
                            <div className="hd-funnel-chart">
                                {funnelStages.map((stage) => {
                                    const val = funnel[stage.key] || 0;
                                    const pct = funnelMax > 0 ? (val / funnelMax) * 100 : 0;
                                    return (
                                        <div key={stage.key} className="hd-funnel-row">
                                            <span className="hd-funnel-label">{stage.label}</span>
                                            <div className="hd-funnel-bar-track">
                                                <div
                                                    className="hd-funnel-bar-fill"
                                                    style={{ width: `${Math.max(pct, 2)}%`, background: stage.color }}
                                                />
                                            </div>
                                            <span className="hd-funnel-count">{val}</span>
                                        </div>
                                    );
                                })}
                            </div>
                        </div>

                        {/* ═══ TWO-COLUMN: Recent Interviews + Job Roles ═══ */}
                        <div className="hd-two-col">
                            {/* Left: Recent Interviews */}
                            <div className="hd-section-card">
                                <h2 className="hd-section-title">Recent Interviews</h2>
                                <p className="hd-section-subtitle">Latest completed AI interviews</p>
                                {recentInterviews.length === 0 ? (
                                    <div className="hd-empty-mini">No completed interviews yet</div>
                                ) : (
                                    <div className="hd-interview-list">
                                        {recentInterviews.map((iv, i) => (
                                            <div key={i} className="hd-interview-item">
                                                <div className="hd-iv-avatar">
                                                    {(iv.candidate_name || "?").charAt(0).toUpperCase()}
                                                </div>
                                                <div className="hd-iv-info">
                                                    <div className="hd-iv-name">{iv.candidate_name}</div>
                                                    <div className="hd-iv-role">{iv.role}</div>
                                                </div>
                                                <div className="hd-iv-score-wrap">
                                                    <div className="hd-iv-score">{iv.ai_score * 10}%</div>
                                                    <span className={`report-rec-badge ${getRecBadgeClass(iv.recommendation)}`}>
                                                        {iv.recommendation}
                                                    </span>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>

                            {/* Right: Job Roles */}
                            <div className="hd-section-card">
                                <div className="hd-section-header-row">
                                    <div>
                                        <h2 className="hd-section-title">Job Roles</h2>
                                        <p className="hd-section-subtitle">Your active job postings</p>
                                    </div>
                                    <Link to="/jobs/new" className="dash-btn-outline hd-btn-sm">+ New Job</Link>
                                </div>
                                {jobs.length === 0 ? (
                                    <div className="hd-empty-mini">No jobs created yet</div>
                                ) : (
                                    <div className="hd-job-list">
                                        {jobs.map((job) => (
                                            <Link to={`/jobs/${job._id}`} key={job._id} className="hd-job-item">
                                                <div className="hd-job-header">
                                                    <h4>{job.title}</h4>
                                                    <span className={`dash-card-status ${job.status}`}>{job.status}</span>
                                                </div>
                                                <div className="hd-job-metrics">
                                                    <div className="hd-job-metric">
                                                        <span className="hd-jm-val">{job.applicants}</span>
                                                        <span className="hd-jm-label">Applicants</span>
                                                    </div>
                                                    <div className="hd-job-metric">
                                                        <span className="hd-jm-val">{job.interviews_scheduled}</span>
                                                        <span className="hd-jm-label">Scheduled</span>
                                                    </div>
                                                    <div className="hd-job-metric">
                                                        <span className="hd-jm-val">{job.interviews_completed}</span>
                                                        <span className="hd-jm-label">Completed</span>
                                                    </div>
                                                    <div className="hd-job-metric">
                                                        <span className="hd-jm-val hd-jm-highlight">{job.shortlisted}</span>
                                                        <span className="hd-jm-label">Shortlisted</span>
                                                    </div>
                                                </div>
                                            </Link>
                                        ))}
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* ═══ TWO-COLUMN: AI Insights + Skill Scores ═══ */}
                        <div className="hd-two-col">
                            {/* Left: AI Insights / Top Skills */}
                            <div className="hd-section-card">
                                <h2 className="hd-section-title">AI Insights</h2>
                                <p className="hd-section-subtitle">Top skills found across all candidates</p>
                                {topSkills.length === 0 ? (
                                    <div className="hd-empty-mini">Upload resumes to see skill insights</div>
                                ) : (
                                    <div className="hd-skills-chart">
                                        {topSkills.map((sk, i) => {
                                            const maxCount = topSkills[0]?.count || 1;
                                            const pct = (sk.count / maxCount) * 100;
                                            return (
                                                <div key={i} className="hd-skill-row">
                                                    <span className="hd-skill-name">{sk.skill}</span>
                                                    <div className="hd-skill-bar-track">
                                                        <div
                                                            className="hd-skill-bar-fill"
                                                            style={{ width: `${pct}%` }}
                                                        />
                                                    </div>
                                                    <span className="hd-skill-count">{sk.count}</span>
                                                </div>
                                            );
                                        })}
                                    </div>
                                )}
                            </div>

                            {/* Right: Interview Performance / Skill Scores */}
                            <div className="hd-section-card">
                                <h2 className="hd-section-title">Interview Performance</h2>
                                <p className="hd-section-subtitle">Average scores by interview topic</p>
                                {skillScores.length === 0 ? (
                                    <div className="hd-empty-mini">Complete interviews to see performance analytics</div>
                                ) : (
                                    <div className="hd-skills-chart">
                                        {skillScores.map((ss, i) => {
                                            const pct = Math.min(ss.avg_score, 100);
                                            const color = pct >= 70 ? "#22c55e" : pct >= 50 ? "#f59e0b" : "#ef4444";
                                            return (
                                                <div key={i} className="hd-skill-row">
                                                    <span className="hd-skill-name">{ss.topic}</span>
                                                    <div className="hd-skill-bar-track">
                                                        <div
                                                            className="hd-skill-bar-fill"
                                                            style={{ width: `${pct}%`, background: color }}
                                                        />
                                                    </div>
                                                    <span className="hd-skill-count">{ss.avg_score}%</span>
                                                </div>
                                            );
                                        })}
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* ═══ SECTION 7: Quick Actions ═══ */}
                        <div className="hd-quick-actions">
                            <Link to="/jobs/new" className="hd-action-card">
                                <div className="hd-action-icon" style={{ background: "rgba(99,102,241,0.15)" }}>
                                    <svg width="20" height="20" fill="none" stroke="#818cf8" strokeWidth="2" viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                                </div>
                                <span>Create New Job</span>
                            </Link>
                            {jobs.length > 0 && (
                                <Link to={`/jobs/${jobs[0]._id}`} className="hd-action-card">
                                    <div className="hd-action-icon" style={{ background: "rgba(34,197,94,0.15)" }}>
                                        <svg width="20" height="20" fill="none" stroke="#4ade80" strokeWidth="2" viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                                    </div>
                                    <span>Upload Resumes</span>
                                </Link>
                            )}
                            {jobs.length > 0 && (
                                <Link to={`/jobs/${jobs[0]._id}`} className="hd-action-card">
                                    <div className="hd-action-icon" style={{ background: "rgba(168,85,247,0.15)" }}>
                                        <svg width="20" height="20" fill="none" stroke="#c084fc" strokeWidth="2" viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"/></svg>
                                    </div>
                                    <span>View Talent Pool</span>
                                </Link>
                            )}
                        </div>
                    </>
                )}
            </div>
        </div>
    );
}
