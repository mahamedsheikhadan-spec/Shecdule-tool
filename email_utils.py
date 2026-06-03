from datetime import datetime, date, timedelta
from flask import render_template
from flask_mail import Message
from extensions import db, mail
from models import Ticket


def send_daily_recap(app):
    with app.app_context():
        recipients = app.config.get('RECAP_RECIPIENTS', [])
        if not recipients:
            app.logger.warning('No RECAP_RECIPIENTS configured — skipping daily recap.')
            return

        today_start = datetime.combine(date.today(), datetime.min.time())
        now = datetime.utcnow()

        open_tickets = (
            Ticket.query
            .filter_by(status='Open')
            .order_by(Ticket.created_at.asc())
            .all()
        )
        in_progress_tickets = (
            Ticket.query
            .filter_by(status='In Progress')
            .order_by(Ticket.created_at.asc())
            .all()
        )
        resolved_today = (
            Ticket.query
            .filter(
                Ticket.status == 'Resolved',
                Ticket.resolved_at >= today_start,
            )
            .order_by(Ticket.resolved_at.desc())
            .all()
        )

        active = open_tickets + in_progress_tickets
        aging_24 = [t for t in active if t.age_hours() >= 24]
        aging_48 = [t for t in active if t.age_hours() >= 48]
        aging_72 = [t for t in active if t.age_hours() >= 72]

        subject = f'Helpdesk Daily Recap — {date.today().strftime("%B %d, %Y")}'

        html_body = render_template(
            'email/daily_recap.html',
            report_date=date.today(),
            open_tickets=open_tickets,
            in_progress_tickets=in_progress_tickets,
            resolved_today=resolved_today,
            aging_24=aging_24,
            aging_48=aging_48,
            aging_72=aging_72,
        )

        msg = Message(subject=subject, recipients=recipients, html=html_body)
        mail.send(msg)
        app.logger.info(f'Daily recap sent to {recipients}')
