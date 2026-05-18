from __future__ import annotations

import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from ..config import Config
from ..models.candidate import SpeakerCandidate

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).parent / "templates"


class DigestSender:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.jinja = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)), autoescape=True)

    def send_digest(self, candidates: list[SpeakerCandidate]) -> None:
        html = self._render(candidates)
        count = len(candidates)
        subject = f"K8s Speaker Scout — {count} new UK Kubernetes engineer{'s' if count != 1 else ''} ({datetime.utcnow():%Y-%m-%d})"

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.config.email_from
        msg["To"] = self.config.email_to
        msg.attach(MIMEText(html, "html"))

        logger.info("Sending digest to %s (%d candidates)", self.config.email_to, count)
        with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(self.config.smtp_user, self.config.smtp_password)
            smtp.send_message(msg)
        logger.info("Digest sent successfully")

    def send_test(self) -> None:
        from datetime import timezone
        dummy = [
            SpeakerCandidate(
                name="Jane Smith",
                event_name="London Kubernetes User Group",
                talk_title="Zero-downtime deployments with Argo Rollouts",
                source_url="https://www.meetup.com/London-Kubernetes-User-Group/",
                bio_raw="Platform engineer based in London.",
                linkedin_url="https://www.linkedin.com/in/janesmith",
                github_url="https://github.com/janesmith",
                github_confidence=1.0,
                email="jane@example.com",
                twitter_handle="janesmith",
                location_hint="london",
            ),
        ]
        self.send_digest(dummy)

    def _render(self, candidates: list[SpeakerCandidate]) -> str:
        template = self.jinja.get_template("digest.html.j2")
        return template.render(
            candidates=candidates,
            generated_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        )
