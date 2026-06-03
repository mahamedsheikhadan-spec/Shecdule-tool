from datetime import datetime, date, timedelta

from flask import (Blueprint, current_app, flash, jsonify, redirect,
                   render_template, request, url_for)
from sqlalchemy import case, func, or_

from extensions import db
from models import (CATEGORIES, PRIORITY_MAP, STATUSES, Ticket, TicketNote,
                    generate_ticket_number)

main = Blueprint('main', __name__)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@main.route('/')
def dashboard():
    today_start = datetime.combine(date.today(), datetime.min.time())
    now = datetime.utcnow()

    open_count = Ticket.query.filter_by(status='Open').count()
    in_progress_count = Ticket.query.filter_by(status='In Progress').count()
    resolved_today = Ticket.query.filter(
        Ticket.status == 'Resolved',
        Ticket.resolved_at >= today_start,
    ).count()
    critical_count = Ticket.query.filter(
        Ticket.status.in_(['Open', 'In Progress']),
        Ticket.priority == 'Critical',
    ).count()

    recent_tickets = (
        Ticket.query.order_by(Ticket.created_at.desc()).limit(10).all()
    )

    locations = [
        row[0]
        for row in db.session.query(Ticket.store_location)
        .distinct()
        .order_by(Ticket.store_location)
        .all()
    ]

    aging_24 = Ticket.query.filter(
        Ticket.status.in_(['Open', 'In Progress']),
        Ticket.created_at <= now - timedelta(hours=24),
    ).count()
    aging_48 = Ticket.query.filter(
        Ticket.status.in_(['Open', 'In Progress']),
        Ticket.created_at <= now - timedelta(hours=48),
    ).count()
    aging_72 = Ticket.query.filter(
        Ticket.status.in_(['Open', 'In Progress']),
        Ticket.created_at <= now - timedelta(hours=72),
    ).count()

    category_data = (
        db.session.query(Ticket.category, func.count(Ticket.id).label('cnt'))
        .filter(Ticket.status.in_(['Open', 'In Progress']))
        .group_by(Ticket.category)
        .all()
    )

    return render_template(
        'dashboard.html',
        open_count=open_count,
        in_progress_count=in_progress_count,
        resolved_today=resolved_today,
        critical_count=critical_count,
        recent_tickets=recent_tickets,
        locations=locations,
        aging_24=aging_24,
        aging_48=aging_48,
        aging_72=aging_72,
        category_data=category_data,
    )


# ---------------------------------------------------------------------------
# Ticket list
# ---------------------------------------------------------------------------

@main.route('/tickets')
def ticket_list():
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('TICKETS_PER_PAGE', 20)

    query = Ticket.query

    search = request.args.get('search', '').strip()
    if search:
        query = query.filter(
            or_(
                Ticket.ticket_number.ilike(f'%{search}%'),
                Ticket.store_location.ilike(f'%{search}%'),
                Ticket.submitter_name.ilike(f'%{search}%'),
                Ticket.description.ilike(f'%{search}%'),
                Ticket.category.ilike(f'%{search}%'),
                Ticket.vendor_ticket_number.ilike(f'%{search}%'),
            )
        )

    location = request.args.get('location', '').strip()
    if location:
        query = query.filter_by(store_location=location)

    status = request.args.get('status', '').strip()
    if status:
        query = query.filter_by(status=status)

    priority = request.args.get('priority', '').strip()
    if priority:
        query = query.filter_by(priority=priority)

    category = request.args.get('category', '').strip()
    if category:
        query = query.filter_by(category=category)

    sort = request.args.get('sort', 'newest')
    if sort == 'oldest':
        query = query.order_by(Ticket.created_at.asc())
    elif sort == 'priority':
        priority_order = case(
            (Ticket.priority == 'Critical', 1),
            (Ticket.priority == 'High', 2),
            (Ticket.priority == 'Medium', 3),
            (Ticket.priority == 'Low', 4),
            else_=5,
        )
        query = query.order_by(priority_order, Ticket.created_at.desc())
    elif sort == 'location':
        query = query.order_by(Ticket.store_location.asc(), Ticket.created_at.desc())
    else:
        query = query.order_by(Ticket.created_at.desc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    locations = [
        row[0]
        for row in db.session.query(Ticket.store_location)
        .distinct()
        .order_by(Ticket.store_location)
        .all()
    ]

    return render_template(
        'ticket_list.html',
        tickets=pagination.items,
        pagination=pagination,
        locations=locations,
        categories=CATEGORIES,
        statuses=STATUSES,
        priorities=['Critical', 'High', 'Medium', 'Low'],
        search=search,
        selected_location=location,
        selected_status=status,
        selected_priority=priority,
        selected_category=category,
        sort=sort,
    )


# ---------------------------------------------------------------------------
# New ticket
# ---------------------------------------------------------------------------

@main.route('/tickets/new', methods=['GET', 'POST'])
def new_ticket():
    if request.method == 'POST':
        store_location = request.form.get('store_location', '').strip()
        submitter_name = request.form.get('submitter_name', '').strip()
        category = request.form.get('category', '').strip()
        description = request.form.get('description', '').strip()

        errors = []
        if not store_location:
            errors.append('Store location is required.')
        if not submitter_name:
            errors.append('Submitter name is required.')
        if not category or category not in CATEGORIES:
            errors.append('Please select a valid category.')
        if not description:
            errors.append('Description is required.')

        if errors:
            for msg in errors:
                flash(msg, 'danger')
            return render_template(
                'submit_ticket.html',
                categories=CATEGORIES,
                priority_map=PRIORITY_MAP,
                form_data=request.form,
            )

        priority = PRIORITY_MAP.get(category, 'Medium')
        ticket_number = generate_ticket_number()

        ticket = Ticket(
            ticket_number=ticket_number,
            store_location=store_location,
            submitter_name=submitter_name,
            category=category,
            description=description,
            priority=priority,
            status='Open',
        )
        db.session.add(ticket)
        db.session.commit()

        flash(
            f'Ticket <strong>{ticket_number}</strong> created — '
            f'Priority: <strong>{priority}</strong>',
            'success',
        )
        return redirect(url_for('main.ticket_detail', ticket_id=ticket.id))

    return render_template(
        'submit_ticket.html',
        categories=CATEGORIES,
        priority_map=PRIORITY_MAP,
        form_data={},
    )


# ---------------------------------------------------------------------------
# Ticket detail
# ---------------------------------------------------------------------------

@main.route('/tickets/<int:ticket_id>')
def ticket_detail(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    notes = ticket.notes.all()
    return render_template(
        'ticket_detail.html',
        ticket=ticket,
        notes=notes,
        statuses=STATUSES,
    )


# ---------------------------------------------------------------------------
# Update ticket (status + escalation fields)
# ---------------------------------------------------------------------------

@main.route('/tickets/<int:ticket_id>/update', methods=['POST'])
def update_ticket(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)

    new_status = request.form.get('status', '').strip()
    if new_status and new_status in STATUSES:
        old_status = ticket.status
        ticket.status = new_status
        if new_status == 'Resolved' and old_status != 'Resolved':
            ticket.resolved_at = datetime.utcnow()
        elif new_status != 'Resolved':
            ticket.resolved_at = None

    troubleshooting_notes = request.form.get('troubleshooting_notes', '').strip()
    if troubleshooting_notes:
        ticket.troubleshooting_notes = troubleshooting_notes

    vendor_ticket_number = request.form.get('vendor_ticket_number', '').strip()
    if vendor_ticket_number:
        ticket.vendor_ticket_number = vendor_ticket_number

    ticket.updated_at = datetime.utcnow()
    db.session.commit()

    flash('Ticket updated successfully.', 'success')
    return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))


# ---------------------------------------------------------------------------
# Add internal note
# ---------------------------------------------------------------------------

@main.route('/tickets/<int:ticket_id>/add-note', methods=['POST'])
def add_note(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)

    note_text = request.form.get('note', '').strip()
    created_by = request.form.get('created_by', '').strip()

    if not note_text:
        flash('Note text cannot be empty.', 'danger')
        return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))
    if not created_by:
        flash('Your name is required to add a note.', 'danger')
        return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))

    note = TicketNote(
        ticket_id=ticket_id,
        note=note_text,
        created_by=created_by,
    )
    db.session.add(note)
    ticket.updated_at = datetime.utcnow()
    db.session.commit()

    flash('Note added.', 'success')
    return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))


# ---------------------------------------------------------------------------
# Escalate ticket
# ---------------------------------------------------------------------------

@main.route('/tickets/<int:ticket_id>/escalate', methods=['POST'])
def escalate_ticket(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)

    # Accept inline updates from the escalation form
    t_notes = request.form.get('troubleshooting_notes', '').strip()
    v_ticket = request.form.get('vendor_ticket_number', '').strip()
    if t_notes:
        ticket.troubleshooting_notes = t_notes
    if v_ticket:
        ticket.vendor_ticket_number = v_ticket
    db.session.flush()

    missing = []
    if not ticket.troubleshooting_notes:
        missing.append('Troubleshooting Notes')
    if not ticket.vendor_ticket_number:
        missing.append('Vendor Ticket Number')

    if missing:
        flash(
            f'Cannot escalate — required fields missing: {", ".join(missing)}.',
            'danger',
        )
        db.session.rollback()
        return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))

    ticket.escalated = True
    ticket.updated_at = datetime.utcnow()
    db.session.commit()

    flash(
        f'Ticket {ticket.ticket_number} has been escalated to vendor support.',
        'warning',
    )
    return redirect(url_for('main.ticket_detail', ticket_id=ticket_id))


# ---------------------------------------------------------------------------
# Manual recap trigger
# ---------------------------------------------------------------------------

@main.route('/send-recap', methods=['POST'])
def send_recap():
    from email_utils import send_daily_recap
    try:
        send_daily_recap(current_app._get_current_object())
        flash('Daily recap email sent successfully.', 'success')
    except Exception as exc:
        flash(f'Failed to send recap: {exc}', 'danger')
    return redirect(url_for('main.dashboard'))


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

@main.route('/api/locations')
def api_locations():
    rows = (
        db.session.query(Ticket.store_location)
        .distinct()
        .order_by(Ticket.store_location)
        .all()
    )
    return jsonify([r[0] for r in rows])


@main.route('/api/priority-for-category')
def api_priority_for_category():
    cat = request.args.get('category', '')
    return jsonify({'priority': PRIORITY_MAP.get(cat, '')})
