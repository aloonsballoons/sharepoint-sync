#!/usr/bin/env python3
"""
Automatic subscription renewal service for Microsoft Graph API webhooks.
Runs periodically to renew subscriptions before they expire.
"""

import json
import time
import os
import sys
from datetime import datetime, timedelta, timezone
import logging
import schedule
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from webhook.create_subscription import SubscriptionManager
from src.auth.graph_auth import GraphAuthenticator
from src.utils.timezone_utils import get_aest_now, parse_sharepoint_timestamp, AEST

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



class SubscriptionRenewalService:
    """Service to automatically renew Graph API subscriptions."""
    
    def __init__(self, authenticator, webhook_url, config_path='config/sites_config.json', 
                 renewal_days_before_expiry=7):
        """
        Initialize renewal service.
        
        Args:
            authenticator: GraphAuthenticator instance for token management
            webhook_url: Public URL where webhook server is listening
            config_path: Path to sites configuration file
            renewal_days_before_expiry: Days before expiry to trigger renewal
        """
        self.authenticator = authenticator
        self.manager = SubscriptionManager(
            authenticator=authenticator,
            webhook_url=webhook_url,
            config_path=config_path
        )
        self.renewal_threshold = timedelta(days=renewal_days_before_expiry)
        self.subscriptions_file = 'webhook/subscriptions.json'
    
    def check_and_renew_subscriptions(self):
        """Check all subscriptions and renew those approaching expiration."""
        logger.info("Checking subscriptions for renewal...")
        
        try:
            subscriptions = self.manager.list_subscriptions()
            renewed_count = 0
            failed_count = 0
            
            for subscription in subscriptions:
                sub_id = subscription.get('id')
                expiration_str = subscription.get('expirationDateTime')
                
                if self._needs_renewal(expiration_str):
                    logger.info(f"Renewing subscription: {sub_id}")
                    
                    if self.manager.renew_subscription(sub_id):
                        renewed_count += 1
                        logger.info(f"Successfully renewed: {sub_id}")
                    else:
                        failed_count += 1
                        logger.error(f"Failed to renew: {sub_id}")
            
            logger.info(f"Renewal complete: {renewed_count} renewed, {failed_count} failed")
            
            if renewed_count > 0:
                self._update_local_subscriptions()
            
        except Exception as e:
            logger.error(f"Error during renewal check: {e}")
    
    def _needs_renewal(self, expiration_str):
        """
        Check if subscription needs renewal.
        
        Args:
            expiration_str: Expiration datetime string from Graph API
        
        Returns:
            True if renewal is needed
        """
        try:
            # Parse expiration time (UTC from Graph API) and convert to AEST for comparison
            expiration = parse_sharepoint_timestamp(expiration_str)
            time_until_expiry = expiration - get_aest_now()
            
            if time_until_expiry <= self.renewal_threshold:
                logger.info(f"Subscription expires in {time_until_expiry.days} days - renewal needed")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error parsing expiration date: {e}")
            return True
    
    def _update_local_subscriptions(self):
        """Update local subscriptions file with current state."""
        try:
            subscriptions = self.manager.list_subscriptions()
            
            with open(self.subscriptions_file, 'w') as f:
                json.dump(subscriptions, f, indent=2)
            
            logger.info("Updated local subscriptions file")
            
        except Exception as e:
            logger.error(f"Error updating subscriptions file: {e}")
    
    def recreate_expired_subscriptions(self):
        """Recreate any subscriptions that have expired."""
        logger.info("Checking for expired subscriptions to recreate...")
        
        try:
            current_subs = self.manager.list_subscriptions()
            
            if len(current_subs) == 0:
                logger.info("No active subscriptions found, recreating from config")
                new_subs = self.manager.create_subscriptions_from_config()
                
                if new_subs:
                    logger.info(f"Recreated {len(new_subs)} subscriptions")
                    with open(self.subscriptions_file, 'w') as f:
                        json.dump(new_subs, f, indent=2)
                else:
                    logger.error("Failed to recreate subscriptions")
                    
        except Exception as e:
            logger.error(f"Error recreating subscriptions: {e}")
    
    def run_once(self):
        """Run renewal check once."""
        self.check_and_renew_subscriptions()
        self.recreate_expired_subscriptions()
    
    def run_scheduled(self, check_interval_hours=24):
        """
        Run renewal service on a schedule.
        
        Args:
            check_interval_hours: Hours between renewal checks
        """
        logger.info(f"Starting renewal service, checking every {check_interval_hours} hours")
        
        self.run_once()
        
        schedule.every(check_interval_hours).hours.do(self.run_once)
        
        while True:
            schedule.run_pending()
            time.sleep(60)


def main():
    """Main entry point."""
    # Load environment variables
    env_path = Path(__file__).parent.parent / '.env'
    load_dotenv(env_path)
    
    # Get configuration from environment
    config_path = os.environ.get('CONFIG_PATH', 'config/sites_config.json')
    check_interval = int(os.environ.get('RENEWAL_CHECK_HOURS', '24'))
    renewal_days = int(os.environ.get('RENEWAL_DAYS_BEFORE_EXPIRY', '7'))
    run_mode = os.environ.get('RUN_MODE', 'once')
    
    # Get webhook URL from environment
    webhook_url = os.getenv('WEBHOOK_NOTIFICATION_URL')
    if not webhook_url:
        logger.error("Missing WEBHOOK_NOTIFICATION_URL environment variable")
        return
    
    # Initialize authenticator
    tenant_id = os.getenv('AZURE_TENANT_ID')
    client_id = os.getenv('AZURE_CLIENT_ID')
    client_secret = os.getenv('AZURE_CLIENT_SECRET')
    
    if not all([tenant_id, client_id, client_secret]):
        logger.error("Missing Azure credentials in environment variables")
        logger.error("Required: AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET")
        return
    
    try:
        authenticator = GraphAuthenticator(
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret
        )
        
        service = SubscriptionRenewalService(
            authenticator=authenticator,
            webhook_url=webhook_url,
            config_path=config_path,
            renewal_days_before_expiry=renewal_days
        )
        
        if run_mode == 'scheduled':
            service.run_scheduled(check_interval)
        else:
            service.run_once()
            
    except Exception as e:
        logger.error(f"Failed to initialize subscription renewal service: {e}")
        return


if __name__ == '__main__':
    main()