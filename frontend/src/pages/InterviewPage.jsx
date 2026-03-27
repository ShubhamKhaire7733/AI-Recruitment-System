import React, { useEffect, useState, useRef } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api from "../config/axios";
import "./InterviewPage.css";

export default function InterviewPage() {
    const { interviewId } = useParams();
    const navigate = useNavigate();

    // Interview state
    const [interview, setInterview] = useState(null);
    const [currentQuestion, setCurrentQuestion] = useState("");
    const [currentTopic, setCurrentTopic] = useState("");
    const [questionNumber, setQuestionNumber] = useState(1);
    const [topicsCovered, setTopicsCovered] = useState([]);
    const [topicsRemaining, setTopicsRemaining] = useState([]);

    // UI state
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [phase, setPhase] = useState("speaking"); // speaking | recording | processing | done
    const [transcription, setTranscription] = useState("");
    const [isSpeaking, setIsSpeaking] = useState(false);

    // Media
    const [isRecording, setIsRecording] = useState(false);
    const [recordingTime, setRecordingTime] = useState(0);
    const videoRef = useRef(null);
    const streamRef = useRef(null);
    const timerRef = useRef(null);
    const speechRecRef = useRef(null);
    const liveTranscriptRef = useRef("");

    // Report
    const [report, setReport] = useState(null);
    const [generatingReport, setGeneratingReport] = useState(false);

    // Load interview data on mount
    useEffect(() => {
        loadInterview();
        startWebcam();
        return () => {
            stopWebcam();
            if (timerRef.current) clearInterval(timerRef.current);
            if (speechRecRef.current) {
                speechRecRef.current.onend = null;
                speechRecRef.current.stop();
            }
        };
    }, [interviewId]);

    const loadInterview = async () => {
        try {
            const res = await api.get(`/api/interviews/${interviewId}`);
            const data = res.data.interview;
            setInterview(data);
            setCurrentQuestion(data.current_question || "");
            setCurrentTopic(data.current_topic || "");
            setQuestionNumber(data.current_question_number || 1);
            setTopicsCovered(data.topics_covered || []);

            if (data.status === "completed" || data.status === "reported") {
                setPhase("done");
                if (data.report) setReport(data.report);
            } else if (data.current_question) {
                setPhase("speaking");
                setTimeout(() => speakQuestion(data.current_question), 500);
            }
        } catch (err) {
            setError(err.response?.data?.message || "Failed to load interview");
        } finally {
            setLoading(false);
        }
    };

    // ── Webcam ──
    const startWebcam = async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: true,
                audio: true,
            });
            streamRef.current = stream;
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
            }
        } catch (err) {
            console.warn("Webcam access denied:", err);
        }
    };

    const stopWebcam = () => {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach((t) => t.stop());
        }
    };

    // ── Text-to-Speech ──
    const speakQuestion = (text) => {
        if (!window.speechSynthesis) return;
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 0.9;
        utterance.pitch = 1;
        utterance.onstart = () => setIsSpeaking(true);
        utterance.onend = () => {
            setIsSpeaking(false);
            setPhase("recording");
        };
        utterance.onerror = () => {
            setIsSpeaking(false);
            setPhase("recording");
        };
        window.speechSynthesis.speak(utterance);
    };

    // ── Audio Recording with Browser Speech Recognition ──
    const startRecording = () => {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            setError("Speech recognition is not supported in this browser. Please use Chrome or Edge.");
            return;
        }

        liveTranscriptRef.current = "";
        setTranscription("");
        setRecordingTime(0);

        const recognition = new SpeechRecognition();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = "en-US";

        let finalTranscript = "";

        recognition.onresult = (event) => {
            let interim = "";
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    finalTranscript += transcript + " ";
                } else {
                    interim += transcript;
                }
            }
            liveTranscriptRef.current = finalTranscript + interim;
            setTranscription(finalTranscript + interim);
        };

        recognition.onerror = (event) => {
            console.error("Speech recognition error:", event.error);
            if (event.error === "no-speech") {
                // Ignore no-speech errors, keep listening
                return;
            }
            setError(`Speech recognition error: ${event.error}`);
        };

        recognition.onend = () => {
            // If still recording, restart recognition (it auto-stops after silence)
            if (isRecording && speechRecRef.current) {
                try {
                    recognition.start();
                } catch (e) {
                    console.warn("Could not restart recognition:", e);
                }
            }
        };

        try {
            recognition.start();
        } catch (err) {
            console.error("Failed to start speech recognition:", err);
            setError("Failed to start speech recognition. Please check microphone permissions.");
            return;
        }

        speechRecRef.current = recognition;
        setIsRecording(true);

        timerRef.current = setInterval(() => {
            setRecordingTime((prev) => prev + 1);
        }, 1000);
    };

    const stopRecording = () => {
        if (speechRecRef.current) {
            speechRecRef.current.onend = null; // prevent auto-restart
            speechRecRef.current.stop();
            speechRecRef.current = null;
        }
        setIsRecording(false);
        if (timerRef.current) {
            clearInterval(timerRef.current);
            timerRef.current = null;
        }

        // Process the transcribed text
        const finalText = liveTranscriptRef.current.trim();
        if (finalText) {
            setTranscription(finalText);
            processAnswer(finalText);
        } else {
            setError("No speech detected. Please try again.");
            setPhase("recording");
        }
    };

    // ── Process: Send transcribed answer + Get Next Question ──
    const processAnswer = async (text) => {
        try {
            setPhase("processing");

            // Send answer and get next adaptive question
            const nextRes = await api.post(`/api/interviews/${interviewId}/next`, {
                transcription: text,
            });

            if (nextRes.data.should_end) {
                setPhase("done");
                setTopicsCovered(nextRes.data.topics_covered || []);
            } else {
                setCurrentQuestion(nextRes.data.question);
                setCurrentTopic(nextRes.data.topic);
                setQuestionNumber(nextRes.data.question_number);
                setTopicsCovered(nextRes.data.topics_covered || []);
                setTopicsRemaining(nextRes.data.topics_remaining || []);
                setTranscription("");

                // Speak the next question
                setPhase("speaking");
                setTimeout(() => speakQuestion(nextRes.data.question), 800);
            }
        } catch (err) {
            setError(err.response?.data?.message || "Processing failed");
            setPhase("recording"); // let them retry
        }
    };

    // ── Generate Report ──
    const handleGenerateReport = async () => {
        setGeneratingReport(true);
        try {
            const res = await api.post(`/api/interviews/${interviewId}/report`);
            setReport(res.data.report);
        } catch (err) {
            setError(err.response?.data?.message || "Failed to generate report");
        } finally {
            setGeneratingReport(false);
        }
    };

    const formatTime = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

    const topicLabel = (t) =>
    ({
        technical_skills: "Technical Skills",
        problem_solving: "Problem Solving",
        system_design: "System Design",
        behavioral: "Behavioral",
        situational: "Situational",
        communication: "Communication",
    }[t] || t);

    if (loading) {
        return (
            <div className="interview-loading">
                <div className="spinner" />
                <p>Loading interview...</p>
            </div>
        );
    }

    if (error && !currentQuestion) {
        return (
            <div className="interview-error">
                <h2>Error</h2>
                <p>{error}</p>
                <button onClick={() => navigate(-1)}>Go Back</button>
            </div>
        );
    }

    return (
        <div className="interview-room">
            {/* Header */}
            <div className="interview-header">
                <h2>AI Interview Session</h2>
                <div className="interview-meta">
                    <span className="q-number">Question {questionNumber}</span>
                    <span className="topic-badge">{topicLabel(currentTopic)}</span>
                </div>
            </div>

            {error && <div className="interview-alert error">{error}</div>}

            {/* Main Layout */}
            <div className="interview-body">
                {/* Left: Candidate Video */}
                <div className="video-panel">
                    <div className="video-label">Candidate</div>
                    <video ref={videoRef} autoPlay muted playsInline className="video-feed" />
                    {isRecording && (
                        <div className="recording-indicator">
                            <span className="rec-dot" />
                            REC {formatTime(recordingTime)}
                        </div>
                    )}
                </div>

                {/* Right: AI Interviewer + Question */}
                <div className="interviewer-panel">
                    <div className="ai-avatar">
                        <div className="avatar-circle">
                            {isSpeaking ? "🗣️" : "🤖"}
                        </div>
                        <span className="avatar-label">AI Interviewer</span>
                    </div>

                    <div className="question-card">
                        <p className="question-text">{currentQuestion}</p>
                        {isSpeaking && (
                            <div className="speaking-wave">
                                <span /><span /><span /><span /><span />
                            </div>
                        )}
                    </div>

                    {/* Transcription preview */}
                    {transcription && (
                        <div className="transcription-preview">
                            <small>Your answer:</small>
                            <p>{transcription}</p>
                        </div>
                    )}
                </div>
            </div>

            {/* Controls */}
            <div className="interview-controls">
                {phase === "speaking" && (
                    <p className="status-text">🔊 AI is asking the question...</p>
                )}

                {phase === "recording" && !isRecording && (
                    <button className="ctrl-btn record-btn" onClick={startRecording}>
                        🎤 Start Recording Your Answer
                    </button>
                )}

                {phase === "recording" && isRecording && (
                    <button className="ctrl-btn stop-btn" onClick={stopRecording}>
                        ⏹️ Stop Recording ({formatTime(recordingTime)})
                    </button>
                )}

                {phase === "processing" && (
                    <div className="processing-state">
                        <div className="spinner" />
                        <p>Transcribing your answer and generating next question...</p>
                    </div>
                )}

                {phase === "done" && !report && (
                    <div className="done-state">
                        <h3>✅ Interview Complete!</h3>
                        <p>All topics covered. Generate your assessment report.</p>
                        <button
                            className="ctrl-btn report-btn"
                            onClick={handleGenerateReport}
                            disabled={generatingReport}
                        >
                            {generatingReport ? "Generating Report..." : "📊 Generate Assessment Report"}
                        </button>
                    </div>
                )}

                {phase === "done" && report && (
                    <div className="report-card">
                        <h3>📊 Interview Assessment Report</h3>
                        <div className="report-overview">{report.overview}</div>

                        <div className="report-scores">
                            <div className="score-item">
                                <span>Technical</span>
                                <strong>{report.technical_score || 0}/10</strong>
                            </div>
                            <div className="score-item">
                                <span>Communication</span>
                                <strong>{report.communication_score || 0}/10</strong>
                            </div>
                            <div className="score-item">
                                <span>Problem Solving</span>
                                <strong>{report.problem_solving_score || 0}/10</strong>
                            </div>
                            <div className="score-item overall">
                                <span>Overall</span>
                                <strong>{report.overall_score || 0}/10</strong>
                            </div>
                        </div>

                        <div className={`recommendation rec-${(report.recommendation || "").toLowerCase().replace(" ", "-")}`}>
                            {report.recommendation}
                        </div>

                        {report.strengths && (
                            <div className="report-section">
                                <h4>💪 Strengths</h4>
                                <ul>{report.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
                            </div>
                        )}

                        {report.weaknesses && report.weaknesses.length > 0 && (
                            <div className="report-section">
                                <h4>📌 Areas for Improvement</h4>
                                <ul>{report.weaknesses.map((w, i) => <li key={i}>{w}</li>)}</ul>
                            </div>
                        )}

                        {report.detailed_feedback && (
                            <div className="report-section">
                                <h4>📝 Detailed Feedback</h4>
                                <p>{report.detailed_feedback}</p>
                            </div>
                        )}

                        <div className="report-actions">
                            <button
                                className="ctrl-btn download-btn"
                                onClick={async () => {
                                    try {
                                        const res = await api.get(
                                            `/api/interviews/${interviewId}/transcript-pdf`,
                                            { responseType: "blob" }
                                        );
                                        const url = window.URL.createObjectURL(new Blob([res.data]));
                                        const link = document.createElement("a");
                                        link.href = url;
                                        link.setAttribute("download", `Interview_Transcript.pdf`);
                                        document.body.appendChild(link);
                                        link.click();
                                        link.remove();
                                        window.URL.revokeObjectURL(url);
                                    } catch (err) {
                                        setError("Failed to download transcript PDF");
                                    }
                                }}
                            >
                                📥 Download Transcript PDF
                            </button>
                            <button className="ctrl-btn" onClick={() => navigate(-1)}>
                                ← Back to Candidates
                            </button>
                        </div>
                    </div>
                )}
            </div>

            {/* Topic Progress */}
            <div className="topic-progress">
                <h4>Topic Coverage</h4>
                <div className="topic-chips">
                    {["technical_skills", "problem_solving", "system_design", "behavioral", "situational", "communication"].map((t) => (
                        <span key={t} className={`topic-chip ${topicsCovered.includes(t) ? "covered" : ""}`}>
                            {topicsCovered.includes(t) ? "✓" : "○"} {topicLabel(t)}
                        </span>
                    ))}
                </div>
            </div>
        </div>
    );
}
