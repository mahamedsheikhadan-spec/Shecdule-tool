from datetime import datetime
from extensions import db

CATEGORIES = [
    'Network Down',
    'POS Issue',
    'Credit Card Issue',
    'Internet Issue',
    'Hardware Issue',
    'Software Issue',
    'Password Reset',
]

PRIORITY_MAP = {
    'Network Down': 'Critical',
    'POS Issue': 'Critical',
    'Credit Card Issue': 'Critical',
    'Internet Issue': 'High',
    'Hardware Issue': 'High',
    'Software Issue': 'Medium',
    'Password Reset': 'Low',
}

STATUSES = ['Open', 'In Progress', 'Resolved']

PRIORITY_BADGE = {
    'Critical': 'bg-danger text-white',
    'High': 'bg-warning text-dark',
    'Medium': 'bg-info text-dark',
    'Low': 'bg-secondary text-white',
}

STATUS_BADGE = {
    'Open': 'bg-danger text-white',
    'In Progress': 'bg-warning text-dark',
    'Resolved': 'bg-success text-white',
}

PRIORITY_ORDER = {'Critical': 1, 'High': 2, 'Medium': 3, 'Low': 4}


def generate_ticket_number():
    from datetime import date
    today = date.today().strftime('%Y%m%d')
    count = Ticket.query.filter(
        Ticket.ticket_number.like(f'TKT-{today}-%')
    ).count() + 1
    return f'TKT-{today}-{count:04d}'


class Ticket(db.Model):
    __tablename__ = 'tickets'

    id = db.Column(db.Integer, primary_key=True)
    ticket_number = db.Column(db.String(25), unique=True, nullable=False)
    store_location = db.Column(db.String(100), nullable=False)
    submitter_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='Open')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = db.Column(db.DateTime, nullable=True)
    troubleshooting_notes = db.Column(db.Text, nullable=True)
    vendor_ticket_number = db.Column(db.String(100), nullable=True)
    escalated = db.Column(db.Boolean, default=False)

    notes = db.relationship(
        'TicketNote', backref='ticket', lazy='dynamic',
        cascade='all, delete-orphan',
        order_by='TicketNote.created_at.desc()'
    )

    def age_hours(self):
        base = (self.resolved_at
                if self.status == 'Resolved' and self.resolved_at
                else datetime.utcnow())
        delta = base - self.created_at
        return round(delta.total_seconds() / 3600, 1)

    def age_display(self):
        hours = self.age_hours()
        if hours < 1:
            return f'{int(hours * 60)}m'
        if hours < 24:
            return f'{int(hours)}h'
        return f'{hours / 24:.1f}d'

    def priority_badge(self):
        return PRIORITY_BADGE.get(self.priority, 'bg-secondary text-white')

    def status_badge(self):
        return STATUS_BADGE.get(self.status, 'bg-secondary text-white')

    def can_escalate(self):
        return bool(
            not self.escalated
            and self.troubleshooting_notes
            and self.troubleshooting_notes.strip()
            and self.vendor_ticket_number
            and self.vendor_ticket_number.strip()
        )

    def __repr__(self):
        return f'<Ticket {self.ticket_number}>'


class TicketNote(db.Model):
    __tablename__ = 'ticket_notes'

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('tickets.id'), nullable=False)
    note = db.Column(db.Text, nullable=False)
    created_by = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<TicketNote {self.id}>'
