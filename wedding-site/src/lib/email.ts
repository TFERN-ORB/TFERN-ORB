import "server-only";

import nodemailer from "nodemailer";

let transporter: nodemailer.Transporter | null | undefined;

function getTransporter() {
  if (transporter !== undefined) return transporter;

  const { SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD } = process.env;
  if (!SMTP_HOST || !SMTP_USER || !SMTP_PASSWORD) {
    transporter = null;
    return transporter;
  }

  transporter = nodemailer.createTransport({
    host: SMTP_HOST,
    port: SMTP_PORT ? Number(SMTP_PORT) : 587,
    secure: Number(SMTP_PORT) === 465,
    auth: { user: SMTP_USER, pass: SMTP_PASSWORD },
  });
  return transporter;
}

export async function sendEmail(options: { to: string; subject: string; html: string; text: string }) {
  const client = getTransporter();
  if (!client) {
    console.warn(
      `[email] SMTP not configured — skipping email "${options.subject}" to ${options.to}`
    );
    return { sent: false as const };
  }

  const from = process.env.EMAIL_FROM ?? process.env.SMTP_USER!;
  await client.sendMail({
    from: `Tom & Rachel <${from}>`,
    to: options.to,
    subject: options.subject,
    html: options.html,
    text: options.text,
  });
  return { sent: true as const };
}
