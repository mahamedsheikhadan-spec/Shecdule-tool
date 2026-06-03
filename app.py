import atexit
import logging
import os

from flask import Flask

from config import Config
from extensions import db, mail

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s — %(message)s',
)


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    mail.init_app(app)

    from routes import main
    app.register_blueprint(main)

    return app


def _start_scheduler(app):
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        from email_utils import send_daily_recap

        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            func=lambda: send_daily_recap(app),
            trigger=CronTrigger(hour=8, minute=0),
            id='daily_recap',
            replace_existing=True,
            misfire_grace_time=3600,
        )
        scheduler.start()
        atexit.register(lambda: scheduler.shutdown(wait=False))
        app.logger.info('Daily recap scheduler started (fires at 08:00).')
        return scheduler
    except Exception as exc:
        app.logger.warning(f'Scheduler not started: {exc}')
        return None


if __name__ == '__main__':
    app = create_app()

    with app.app_context():
        db.create_all()
        app.logger.info('Database tables ensured.')

    _start_scheduler(app)

    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() in ('true', '1', 'yes')
    app.run(host='0.0.0.0', port=port, debug=debug)
