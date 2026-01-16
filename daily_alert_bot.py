#!/usr/bin/env python3
"""
Daily Alert Slack Bot
Sends a scheduled alert to Slack channel at 23:00 UTC every day.
Supports interactive buttons (Done/Repeat) to control alert behavior.
"""

import os
import json
import time
import threading
import requests
from datetime import datetime, timezone, timedelta
import logging
from flask import Flask, request, jsonify

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('daily_alert_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class DailyAlertBot:
    """Bot that sends daily alerts to Slack at a scheduled time."""
    
    def __init__(self, config_file: str = 'daily_alert_bot.json'):
        """Initialize the bot with configuration."""
        self.config = self._load_config(config_file)
        self.slack_webhook_url = self.config.get('slack_webhook_url')
        self.interaction_webhook_url = self.config.get('interaction_webhook_url', '')
        self.alert_hour = 10  # 21:00 UTC
        self.alert_minute = 0
        self.state_file = 'daily_alert_state.json'
        self.repeat_interval = 300  # 5 minutes in seconds
        
        # State management
        self.alerts_active = True
        self.repeat_mode = False
        self.last_alert_time = None
        self.next_repeat_time = None
        
        # Load state
        self._load_state()
        
        # Validate configuration
        if not self.slack_webhook_url:
            raise ValueError("slack_webhook_url must be specified in config")
        
        logger.info(f"Initialized Daily Alert Bot")
        logger.info(f"Alert time: {self.alert_hour:02d}:{self.alert_minute:02d} UTC")
        logger.info(f"Alerts active: {self.alerts_active}, Repeat mode: {self.repeat_mode}")
    
    def _load_config(self, config_file: str) -> dict:
        """Load configuration from JSON file."""
        if not os.path.exists(config_file):
            logger.error(f"Config file {config_file} not found.")
            raise FileNotFoundError(f"Config file {config_file} not found. Please create it with slack_webhook_url.")
        
        with open(config_file, 'r') as f:
            return json.load(f)
    
    def _load_state(self):
        """Load bot state from file."""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'r') as f:
                    state = json.load(f)
                    self.alerts_active = state.get('alerts_active', True)
                    self.repeat_mode = state.get('repeat_mode', False)
                    if state.get('last_alert_time'):
                        self.last_alert_time = datetime.fromisoformat(state['last_alert_time'])
                    if state.get('next_repeat_time'):
                        self.next_repeat_time = datetime.fromisoformat(state['next_repeat_time'])
            except Exception as e:
                logger.warning(f"Error loading state: {e}")
    
    def _save_state(self):
        """Save bot state to file."""
        state = {
            'alerts_active': self.alerts_active,
            'repeat_mode': self.repeat_mode,
            'last_alert_time': self.last_alert_time.isoformat() if self.last_alert_time else None,
            'next_repeat_time': self.next_repeat_time.isoformat() if self.next_repeat_time else None
        }
        with open(self.state_file, 'w') as f:
            json.dump(state, f, indent=2)
    
    def _get_alert_message(self) -> dict:
        """Get the alert message with interactive buttons."""
        message = {
            "text": "🚀 Daily Alert - Model Upload Reminder",
            "blocks": [
                {
                    "type": "header",
                    "text": {
                        "type": "plain_text",
                        "text": "🚀 Model Upload Reminder"
                    }
                },
                {
                    "type": "divider"
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "📤 *Please upload the new models before the contest starts.*\n\n🎯 *Today, you will become top!* 🤞\n\n⏰ Don't forget to prepare everything for success!"
                    }
                },
                {
                    "type": "divider"
                },
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {
                                "type": "plain_text",
                                "text": "✅ Done"
                            },
                            "style": "primary",
                            "value": "done",
                            "action_id": "alert_done"
                        },
                        {
                            "type": "button",
                            "text": {
                                "type": "plain_text",
                                "text": "🔄 Repeat"
                            },
                            "value": "repeat",
                            "action_id": "alert_repeat"
                        }
                    ]
                }
            ]
        }
        return message
    
    def _send_startup_message(self) -> bool:
        """Send startup notification to Slack channel."""
        now_utc = datetime.now(timezone.utc)
        message = {
            "text": "Daily Alert Bot Started",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f":robot_face: *Daily Alert Bot is now running!*\n\nBot will send alerts at *21:00 UTC* daily.\nStarted at: {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}"
                    }
                }
            ]
        }
        
        try:
            response = requests.post(
                self.slack_webhook_url,
                json=message,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            response.raise_for_status()
            logger.info("Successfully sent startup message to Slack")
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending startup message: {e}")
            return False
    
    def _send_slack_alert(self) -> bool:
        """Send alert to Slack channel."""
        if not self.alerts_active:
            logger.info("Alerts are inactive, skipping send")
            return False
            
        message = self._get_alert_message()
        
        try:
            response = requests.post(
                self.slack_webhook_url,
                json=message,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            response.raise_for_status()
            self.last_alert_time = datetime.now(timezone.utc)
            logger.info("Successfully sent daily alert to Slack")
            self._save_state()
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending Slack alert: {e}")
            return False
    
    def handle_button_click(self, action_id: str, user: dict) -> dict:
        """Handle button click from Slack interaction."""
        username = user.get('name', 'Unknown')
        
        if action_id == 'alert_done':
            self.alerts_active = False
            self.repeat_mode = False
            self.next_repeat_time = None
            self._save_state()
            logger.info(f"User {username} clicked 'Done' - alerts stopped")
            return {
                "text": f":white_check_mark: Alerts stopped by {username}. No more alerts will be sent.",
                "replace_original": True
            }
        
        elif action_id == 'alert_repeat':
            self.alerts_active = True
            self.repeat_mode = True
            self.next_repeat_time = datetime.now(timezone.utc) + timedelta(seconds=self.repeat_interval)
            self._save_state()
            logger.info(f"User {username} clicked 'Repeat' - alerts will repeat every 5 minutes")
            return {
                "text": f":repeat: Repeat mode activated by {username}. Alerts will be sent every 5 minutes.",
                "replace_original": True
            }
        
        return {"text": "Unknown action"}
    
    def _is_alert_time(self) -> bool:
        """Check if current time is the alert time (23:00 UTC)."""
        now_utc = datetime.now(timezone.utc)
        return now_utc.hour == self.alert_hour and now_utc.minute == self.alert_minute
    
    def _should_send_repeat_alert(self) -> bool:
        """Check if we should send a repeat alert."""
        if not self.repeat_mode or not self.alerts_active:
            return False
        
        if not self.next_repeat_time:
            return False
        
        now_utc = datetime.now(timezone.utc)
        return now_utc >= self.next_repeat_time
    
    def run(self):
        """Run the bot in a continuous loop."""
        logger.info("Starting Daily Alert Bot...")
        logger.info(f"Will send alerts at {self.alert_hour:02d}:{self.alert_minute:02d} UTC daily")
        logger.info("Press Ctrl+C to stop")
        
        # Send startup message
        self._send_startup_message()
        
        # Check if current time has already passed 21:00 UTC today
        now_utc = datetime.now(timezone.utc)
        alert_time_today = now_utc.replace(hour=self.alert_hour, minute=self.alert_minute, second=0, microsecond=0)
        
        if now_utc >= alert_time_today:
            # Time has passed, send alert immediately and start repeat mode
            logger.info(f"Current time ({now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}) has passed alert time. Sending alert immediately and starting repeat mode.")
            if self._send_slack_alert():
                self.repeat_mode = True
                self.next_repeat_time = now_utc + timedelta(seconds=self.repeat_interval)
                self._save_state()
                logger.info("Alert sent. Repeat mode activated - alerts will continue every 5 minutes until canceled.")
        
        last_sent_date = None
        
        try:
            while True:
                now_utc = datetime.now(timezone.utc)
                current_date = now_utc.date()
                
                # Check for repeat alerts (every 5 minutes when in repeat mode)
                if self._should_send_repeat_alert():
                    logger.info(f"Repeat alert time reached: {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}")
                    if self._send_slack_alert():
                        # Schedule next repeat
                        self.next_repeat_time = now_utc + timedelta(seconds=self.repeat_interval)
                        self._save_state()
                    else:
                        logger.warning("Failed to send repeat alert, will retry")
                
                # Check for daily scheduled alert (21:00 UTC)
                if self._is_alert_time() and last_sent_date != current_date:
                    logger.info(f"Daily alert time reached: {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}")
                    if self._send_slack_alert():
                        last_sent_date = current_date
                        # Start repeat mode after daily alert
                        self.repeat_mode = True
                        self.next_repeat_time = now_utc + timedelta(seconds=self.repeat_interval)
                        self._save_state()
                        logger.info("Daily alert sent. Repeat mode activated - alerts will continue every 5 minutes until canceled.")
                    else:
                        logger.warning("Failed to send alert, will retry in next minute")
                
                # Sleep for 60 seconds (check every minute)
                time.sleep(60)
                
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)


# Flask app for handling Slack interactions
app = Flask(__name__)
bot_instance = None


@app.route('/slack/interactions', methods=['POST'])
def handle_slack_interaction():
    """Handle Slack button interactions."""
    try:
        data = request.form.to_dict()
        
        # Slack sends interactions as form data with a 'payload' field
        if 'payload' in data:
            payload = json.loads(data['payload'])
            
            if payload.get('type') == 'block_actions':
                actions = payload.get('actions', [])
                if actions:
                    action = actions[0]
                    action_id = action.get('action_id')
                    user = payload.get('user', {})
                    
                    if bot_instance:
                        response = bot_instance.handle_button_click(action_id, user)
                        return jsonify(response)
        
        return jsonify({"text": "Invalid request"}), 400
        
    except Exception as e:
        logger.error(f"Error handling Slack interaction: {e}", exc_info=True)
        return jsonify({"text": "Error processing request"}), 500


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "ok"})


def run_flask_server(port=5000):
    """Run Flask server in a separate thread."""
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


def main():
    """Main entry point."""
    import sys
    
    config_file = sys.argv[1] if len(sys.argv) > 1 else 'daily_alert_bot.json'
    webhook_port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
    
    global bot_instance
    
    try:
        bot_instance = DailyAlertBot(config_file)
        
        # Start Flask server in a separate thread for handling interactions
        flask_thread = threading.Thread(target=run_flask_server, args=(webhook_port,), daemon=True)
        flask_thread.start()
        logger.info(f"Flask webhook server started on port {webhook_port}")
        logger.info(f"Configure Slack interaction URL: http://your-server:{webhook_port}/slack/interactions")
        
        # Run the bot
        bot_instance.run()
        
    except Exception as e:
        logger.error(f"Failed to start bot: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
