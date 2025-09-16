#!/usr/bin/env python3
"""
Setup webhook subscriptions using credentials from .env file.
"""

import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv
import logging

# Add parent directory to path to import existing modules
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from create_subscription import SubscriptionManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class WebhookSetup:
    """Setup webhooks using existing Azure credentials."""
    
    def __init__(self):
        """Initialize with credentials from .env file."""
        # Load environment variables from .env file
        env_path = Path(__file__).parent.parent / '.env'
        load_dotenv(env_path)
        
        self.tenant_id = os.getenv('AZURE_TENANT_ID')
        self.client_id = os.getenv('AZURE_CLIENT_ID')
        self.client_secret = os.getenv('AZURE_CLIENT_SECRET')
        self.webhook_url = os.getenv('WEBHOOK_NOTIFICATION_URL')
        
        if not all([self.tenant_id, self.client_id, self.client_secret]):
            raise ValueError("Missing Azure credentials in .env file")
        
        # Initialize the GraphAuthenticator
        self.authenticator = GraphAuthenticator(
            tenant_id=self.tenant_id,
            client_id=self.client_id,
            client_secret=self.client_secret
        )
        
        logger.info(f"Loaded credentials for tenant: {self.tenant_id}")
        if self.webhook_url:
            logger.info(f"Webhook URL loaded from .env: {self.webhook_url}")
    
    def get_access_token(self):
        """
        Get Microsoft Graph access token using the centralized authenticator.
        
        Returns:
            Access token string or None
        """
        access_token = self.authenticator.get_access_token()
        
        if access_token:
            # Save token for reference
            os.makedirs('webhook', exist_ok=True)
            with open('webhook/access_token.txt', 'w') as f:
                f.write(access_token)
        
        return access_token
    
    def setup_subscriptions(self):
        """
        Create webhook subscriptions for all configured sites.
        Only creates subscriptions if webhooks are enabled in config.
        
        Returns:
            List of created subscriptions or empty list if webhooks disabled
        """
        # Check if webhooks are enabled in config
        config_path = Path(__file__).parent.parent / 'config' / 'sites_config.json'
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
                
            if not config.get('sync_settings', {}).get('enable_webhooks', False):
                logger.info("Webhooks are disabled in configuration (enable_webhooks: false)")
                return []
        except Exception as e:
            logger.error(f"Failed to read config: {e}")
            return []
        
        # Check for webhook URL in .env
        if not self.webhook_url:
            logger.error("WEBHOOK_NOTIFICATION_URL not set in .env file")
            logger.error("Please add: WEBHOOK_NOTIFICATION_URL=https://your-webhook-url.ngrok.io/webhook")
            return []
        
        try:
            # Create subscription manager with authenticator
            manager = SubscriptionManager(
                authenticator=self.authenticator,
                webhook_url=self.webhook_url,
                config_path='config/sites_config.json'
            )
            
            # Create subscriptions from config
            logger.info("Creating webhook subscriptions from configuration...")
            logger.info(f"Using webhook URL: {self.webhook_url}")
            subscriptions = manager.create_subscriptions_from_config()
            
            if subscriptions:
                # Save subscription details
                with open('webhook/subscriptions.json', 'w') as f:
                    json.dump(subscriptions, f, indent=2)
                
                logger.info(f"Successfully created {len(subscriptions)} subscriptions")
                for sub in subscriptions:
                    logger.info(f"  - {sub.get('site_name')}{sub.get('path')}")
                    logger.info(f"    ID: {sub.get('id')}")
                    logger.info(f"    Expires: {sub.get('expirationDateTime')}")
            else:
                logger.warning("No subscriptions were created")
            
            return subscriptions
            
        except Exception as e:
            logger.error(f"Error setting up subscriptions: {e}")
            return []
    
    def list_subscriptions(self):
        """List all active subscriptions."""
        try:
            manager = SubscriptionManager(
                authenticator=self.authenticator,
                webhook_url="",  # Not needed for listing
                config_path='config/sites_config.json'
            )
            
            subscriptions = manager.list_subscriptions()
            
            if subscriptions:
                logger.info(f"Found {len(subscriptions)} active subscriptions:")
                for sub in subscriptions:
                    logger.info(f"  ID: {sub.get('id')}")
                    logger.info(f"  Resource: {sub.get('resource')}")
                    logger.info(f"  Expires: {sub.get('expirationDateTime')}")
            else:
                logger.info("No active subscriptions found")
            
            return subscriptions
            
        except Exception as e:
            logger.error(f"Error listing subscriptions: {e}")
            return []
    
    def renew_all_subscriptions(self):
        """Renew all active subscriptions."""
        try:
            manager = SubscriptionManager(
                authenticator=self.authenticator,
                webhook_url="",  # Not needed for renewing
                config_path='config/sites_config.json'
            )
            
            subscriptions = manager.list_subscriptions()
            renewed = 0
            
            for sub in subscriptions:
                sub_id = sub.get('id')
                if manager.renew_subscription(sub_id):
                    renewed += 1
                    logger.info(f"Renewed subscription: {sub_id}")
            
            logger.info(f"Renewed {renewed} of {len(subscriptions)} subscriptions")
            return renewed > 0
            
        except Exception as e:
            logger.error(f"Error renewing subscriptions: {e}")
            return False
    
    def delete_all_subscriptions(self):
        """Delete all active subscriptions."""
        try:
            manager = SubscriptionManager(
                authenticator=self.authenticator,
                webhook_url="",  # Not needed for deleting
                config_path='config/sites_config.json'
            )
            
            subscriptions = manager.list_subscriptions()
            deleted = 0
            
            for sub in subscriptions:
                sub_id = sub.get('id')
                if manager.delete_subscription(sub_id):
                    deleted += 1
                    logger.info(f"Deleted subscription: {sub_id}")
            
            logger.info(f"Deleted {deleted} of {len(subscriptions)} subscriptions")
            return deleted > 0
            
        except Exception as e:
            logger.error(f"Error deleting subscriptions: {e}")
            return False


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Setup SharePoint webhook subscriptions')
    parser.add_argument('action', choices=['create', 'list', 'renew', 'delete'],
                       help='Action to perform')
    
    args = parser.parse_args()
    
    try:
        setup = WebhookSetup()
        
        if args.action == 'create':
            setup.setup_subscriptions()
        elif args.action == 'list':
            setup.list_subscriptions()
        elif args.action == 'renew':
            setup.renew_all_subscriptions()
        elif args.action == 'delete':
            setup.delete_all_subscriptions()
            
    except Exception as e:
        logger.error(f"Setup failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()