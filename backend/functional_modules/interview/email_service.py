"""
Email Service for Interview Invitations.

Uses Gmail SMTP to send professional interview invite emails
with unique session links to candidates.
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime


def send_verification_email(to_email, user_name, verification_token):
    """
    Send an email verification link to a newly registered user.

    Args:
        to_email: User's email address
        user_name: User's display name
        verification_token: Unique token for email verification

    Returns:
        dict: { "success": bool, "message": str }
    """
    smtp_email = os.getenv("SMTP_EMAIL", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").replace(" ", "").replace("\xa0", "").strip()

    if not smtp_email or not smtp_password:
        print("SMTP credentials not configured. Verification email not sent.")
        return {"success": False, "message": "Email service not configured."}

    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")
    verify_link = f"{frontend_url}/verify-email/{verification_token}"

    subject = f"Verify Your AiCruiter Account"

    html_body = (
        "<!DOCTYPE html>"
        "<html><head><style>"
        "body{font-family:'Segoe UI',Tahoma,sans-serif;margin:0;padding:0;background:#f4f4f9;}"
        ".container{max-width:600px;margin:30px auto;background:#fff;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.08);overflow:hidden;}"
        ".header{background:linear-gradient(135deg,#7b5cff 0%,#6246ea 100%);padding:30px;text-align:center;}"
        ".header h1{color:#fff;margin:0;font-size:24px;}"
        ".header p{color:rgba(255,255,255,0.85);margin:8px 0 0;font-size:14px;}"
        ".body{padding:30px;}"
        ".btn{display:inline-block;background:linear-gradient(135deg,#7b5cff,#6246ea);color:#ffffff!important;padding:14px 32px;border-radius:8px;text-decoration:none;font-weight:600;font-size:16px;margin:20px 0;}"
        ".footer{background:#f8f8fc;padding:20px;text-align:center;font-size:12px;color:#999;}"
        ".link-text{font-size:12px;color:#999;word-break:break-all;margin-top:10px;}"
        "</style></head><body>"
        '<div class="container">'
        '<div class="header">'
        "<h1>AiCruiter</h1>"
        "<p>AI-Powered Interview Platform</p>"
        "</div>"
        '<div class="body">'
        f'<p style="font-size:16px;color:#333;">Hello <strong>{user_name}</strong>,</p>'
        '<p style="color:#555;line-height:1.6;">'
        "Thank you for signing up! Please verify your email address by clicking the button below."
        "</p>"
        '<div style="text-align:center;">'
        f'<a href="{verify_link}" class="btn">Verify My Email</a>'
        "</div>"
        '<p style="font-size:13px;color:#888;margin-top:20px;line-height:1.5;">'
        "If you did not create an account, you can safely ignore this email."
        "</p>"
        '<p class="link-text">'
        "If the button does not work, copy and paste this link:<br>"
        f"{verify_link}"
        "</p>"
        "</div>"
        '<div class="footer">'
        "Sent by AiCruiter - AI-Powered Recruitment Platform"
        "</div>"
        "</div>"
        "</body></html>"
    )

    text_body = (
        f"Hello {user_name},\n\n"
        f"Thank you for signing up for AiCruiter!\n\n"
        f"Please verify your email by visiting this link:\n"
        f"{verify_link}\n\n"
        f"If you did not create an account, you can ignore this email.\n\n"
        f"- AiCruiter Team\n"
    )

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"AiCruiter <{smtp_email}>"
        msg["To"] = to_email

        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)

        print(f"Verification email sent to {to_email}")
        return {"success": True, "message": f"Verification email sent to {to_email}"}

    except Exception as e:
        print(f"Failed to send verification email: {e}")
        return {"success": False, "message": f"Failed to send verification email: {str(e)}"}



def send_interview_invite(to_email, candidate_name, job_title, scheduled_at, interview_link, recruiter_name="Recruiter", timezone_name=""):
    """
    Send an interview invitation email to a candidate.

    Args:
        to_email: Candidate's email address
        candidate_name: Candidate's name
        job_title: Job position title
        scheduled_at: datetime object for the scheduled time (HR's local time)
        interview_link: Full URL of the interview session
        recruiter_name: Name of the recruiter sending the invite
        timezone_name: IANA timezone name (e.g. "Asia/Kolkata") for display

    Returns:
        dict: { "success": bool, "message": str }
    """
    smtp_email = os.getenv("SMTP_EMAIL", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").replace(" ", "").replace("\xa0", "").strip()

    if not smtp_email or not smtp_password:
        print("[WARN] SMTP credentials not configured. Email not sent.")
        return {"success": False, "message": "Email service not configured. Add SMTP_EMAIL and SMTP_PASSWORD to .env"}

    # Format the scheduled time nicely
    if isinstance(scheduled_at, str):
        try:
            # Strip timezone offsets — we already have the HR's local time
            clean = scheduled_at.replace("Z", "").split("+")[0].split(".")[0]
            scheduled_at = datetime.fromisoformat(clean)
        except ValueError:
            pass

    if isinstance(scheduled_at, datetime):
        # Format the time as the HR entered it (local time)
        date_str = scheduled_at.strftime("%B %d, %Y at %I:%M %p")

        # Append timezone abbreviation if available
        if timezone_name:
            try:
                from zoneinfo import ZoneInfo
                tz = ZoneInfo(timezone_name)
                # Get the abbreviation (e.g. IST, EST, PST)
                tz_abbr = scheduled_at.replace(tzinfo=tz).strftime("%Z")
                if tz_abbr:
                    date_str += f" {tz_abbr}"
            except Exception:
                # Fallback: just show the IANA timezone name
                date_str += f" ({timezone_name})"
    else:
        date_str = str(scheduled_at)

    subject = f"Interview Invitation - {job_title}"

    # HTML email body (ASCII-safe with HTML entities for special chars)
    html_body = (
        "<!DOCTYPE html>"
        "<html><head><style>"
        "body{font-family:'Segoe UI',Tahoma,sans-serif;margin:0;padding:0;background:#f4f4f9;}"
        ".container{max-width:600px;margin:30px auto;background:#fff;border-radius:12px;box-shadow:0 4px 20px rgba(0,0,0,0.08);overflow:hidden;}"
        ".header{background:linear-gradient(135deg,#7b5cff 0%,#6246ea 100%);padding:30px;text-align:center;}"
        ".header h1{color:#fff;margin:0;font-size:24px;}"
        ".header p{color:rgba(255,255,255,0.85);margin:8px 0 0;font-size:14px;}"
        ".body{padding:30px;}"
        ".greeting{font-size:16px;color:#333;margin-bottom:20px;}"
        ".info-box{background:#f8f7ff;border-left:4px solid #7b5cff;padding:15px 20px;border-radius:0 8px 8px 0;margin:20px 0;}"
        ".info-box p{margin:6px 0;color:#444;font-size:14px;}"
        ".info-box strong{color:#333;}"
        ".btn{display:inline-block;background:linear-gradient(135deg,#7b5cff,#6246ea);color:#ffffff!important;padding:14px 32px;border-radius:8px;text-decoration:none;font-weight:600;font-size:16px;margin:20px 0;}"
        ".note{font-size:13px;color:#888;margin-top:20px;line-height:1.5;}"
        ".footer{background:#f8f8fc;padding:20px;text-align:center;font-size:12px;color:#999;}"
        ".link-text{font-size:12px;color:#999;word-break:break-all;margin-top:10px;}"
        "</style></head><body>"
        '<div class="container">'
        '<div class="header">'
        "<h1>AiCruiter</h1>"
        "<p>AI-Powered Interview Platform</p>"
        "</div>"
        '<div class="body">'
        f'<p class="greeting">Hello <strong>{candidate_name}</strong>,</p>'
        '<p style="color:#555;line-height:1.6;">'
        "You have been invited to an AI-powered interview for the position below. "
        "Please join at the scheduled time using the button below."
        "</p>"
        '<div class="info-box">'
        f"<p><strong>Position:</strong> {job_title}</p>"
        f"<p><strong>Scheduled:</strong> {date_str}</p>"
        "<p><strong>Duration:</strong> Approximately 15-20 minutes</p>"
        f"<p><strong>Invited by:</strong> {recruiter_name}</p>"
        "</div>"
        '<div style="text-align:center;">'
        f'<a href="{interview_link}" class="btn">Join Interview</a>'
        "</div>"
        '<p class="note">'
        "<strong>Important:</strong><br>"
        "- This link is valid for <strong>30 minutes</strong> after the scheduled time.<br>"
        "- Please ensure you have a working webcam and microphone.<br>"
        "- Use <strong>Google Chrome</strong> or <strong>Microsoft Edge</strong> for the best experience.<br>"
        "- Find a quiet place with good lighting."
        "</p>"
        '<p class="link-text">'
        "If the button does not work, copy and paste this link:<br>"
        f"{interview_link}"
        "</p>"
        "</div>"
        '<div class="footer">'
        "Sent by AiCruiter - AI-Powered Recruitment Platform"
        "</div>"
        "</div>"
        "</body></html>"
    )

    # Plain text fallback (ASCII-safe)
    text_body = (
        f"Hello {candidate_name},\n\n"
        f"You have been invited to an AI-powered interview.\n\n"
        f"Position: {job_title}\n"
        f"Scheduled: {date_str}\n"
        f"Duration: ~15-20 minutes\n\n"
        f"Join your interview here: {interview_link}\n\n"
        f"IMPORTANT:\n"
        f"- This link expires 30 minutes after the scheduled time.\n"
        f"- Use Chrome or Edge for the best experience.\n"
        f"- Ensure webcam and microphone access.\n\n"
        f"- AiCruiter Team\n"
    )

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"AiCruiter <{smtp_email}>"
        msg["To"] = to_email

        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)

        print(f"[OK] Interview invite sent to {to_email}")
        return {"success": True, "message": f"Invitation sent to {to_email}"}

    except smtplib.SMTPAuthenticationError:
        print(f"[ERROR] SMTP authentication failed. Check SMTP_EMAIL and SMTP_PASSWORD in .env")
        return {"success": False, "message": "Email authentication failed. Check SMTP credentials."}
    except Exception as e:
        print(f"[ERROR] Failed to send email: {e}")
        return {"success": False, "message": f"Failed to send email: {str(e)}"}
