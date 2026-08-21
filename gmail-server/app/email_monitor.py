import asyncio
import logging
from datetime import datetime, timezone

from app.agent import ProcessEmailRequest, process_support_email
from app.config import Settings
from app.gmail import InvalidRefreshTokenError, list_latest_messages
from app.supabase import supabase_get

logger = logging.getLogger(__name__)


class EmailMonitor:
    """Background task to monitor Gmail inbox and process new emails automatically."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.running = False
        self.processed_message_ids = set()
        self.last_history_id: str | None = None

    async def start(self):
        """Start the email monitoring loop."""
        if not self.settings.email_monitoring_enabled:
            logger.info("Email monitoring is disabled in settings")
            return

        self.running = True
        logger.info("Starting email monitoring...")
        
        # Load previously processed message IDs from database
        await self.load_processed_messages()
        
        while self.running:
            try:
                await self.check_for_new_emails()
            except InvalidRefreshTokenError as e:
                logger.error(f"Invalid refresh token: {e}")
                logger.error("Email monitoring stopped. Please regenerate the refresh token by running: python get_refresh_token.py")
                logger.error("Then update the GOOGLE_REFRESH_TOKEN in your .env file and restart the server.")
                self.running = False
                break
            except Exception as e:
                logger.error(f"Error checking for new emails: {e}", exc_info=True)
            
            # Wait before next check
            await asyncio.sleep(self.settings.email_poll_interval_seconds)

    async def stop(self):
        """Stop the email monitoring loop."""
        self.running = False
        logger.info("Email monitoring stopped")

    async def load_processed_messages(self):
        """Load previously processed message IDs from Supabase."""
        try:
            response = await supabase_get(
                settings=self.settings,
                table="support_tickets",
                query="select=gmail_message_id"
            )
            
            for ticket in response:
                if ticket.get("gmail_message_id"):
                    self.processed_message_ids.add(ticket["gmail_message_id"])
            
            logger.info(f"Loaded {len(self.processed_message_ids)} previously processed messages")
        except Exception as e:
            logger.warning(f"Could not load processed messages: {e}")

    async def check_for_new_emails(self):
        """Check for new emails and process them."""
        logger.debug("Checking for new emails...")
        
        result = list_latest_messages(
            settings=self.settings,
            limit=2,
            page_token=None,
        )
        
        messages = result.get("messages", [])
        new_messages = [msg for msg in messages if msg["id"] not in self.processed_message_ids]
        
        if new_messages:
            logger.info(f"Found {len(new_messages)} new emails to process")
            
            for message in new_messages:
                await self.process_message(message)
                # Add delay between processing emails to avoid rate limits
                await asyncio.sleep(2)
        else:
            logger.debug("No new emails found")

    async def process_message(self, message: dict):
        """Process a single email through the agent workflow."""
        message_id = message["id"]
        subject = message.get("subject", "No subject")
        from_email = message.get("from", "Unknown")
        
        logger.info(f"Processing email: {subject} from {from_email}")
        
        try:
            request = ProcessEmailRequest(
                gmail_message_id=message_id,
                auto_reply=self.settings.agent_auto_reply_enabled,
                top_k=5,
            )
            
            result = await process_support_email(
                settings=self.settings,
                request=request,
            )
            
            # Mark as processed
            self.processed_message_ids.add(message_id)
            
            # Log the result
            action = result.get("action_taken", "unknown")
            confidence = result.get("confidence", 0)
            requires_human = result.get("requires_human", False)
            
            logger.info(
                f"Email processed: action={action}, confidence={confidence:.2f}, "
                f"requires_human={requires_human}"
            )
            
        except Exception as e:
            logger.error(f"Error processing message {message_id}: {e}", exc_info=True)


# Global monitor instance
_monitor: EmailMonitor | None = None


def get_email_monitor(settings: Settings) -> EmailMonitor:
    """Get or create the global email monitor instance."""
    global _monitor
    if _monitor is None:
        _monitor = EmailMonitor(settings)
    return _monitor
