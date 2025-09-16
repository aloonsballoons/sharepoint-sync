#!/usr/bin/env python3
"""
Test script for subscription renewal functionality.
"""

import os
import sys
import logging
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent))

from src.auth.graph_auth import GraphAuthenticator
from webhook.create_subscription import SubscriptionManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_subscription_renewal():
    """Test subscription renewal functionality."""
    
    # Load environment variables
    env_path = Path(__file__).parent / '.env'
    load_dotenv(env_path)
    
    # Get credentials
    tenant_id = os.getenv('AZURE_TENANT_ID')
    client_id = os.getenv('AZURE_CLIENT_ID')
    client_secret = os.getenv('AZURE_CLIENT_SECRET')
    webhook_url = os.getenv('WEBHOOK_NOTIFICATION_URL')
    
    if not all([tenant_id, client_id, client_secret]):
        logger.error("Missing Azure credentials in .env file")
        return False
    
    try:
        # Initialize authenticator
        authenticator = GraphAuthenticator(
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret
        )
        
        # Initialize subscription manager
        manager = SubscriptionManager(
            authenticator=authenticator,
            webhook_url=webhook_url,
            config_path='config/sites_config.json'
        )
        
        # List current subscriptions
        logger.info("\n=== Current Subscriptions ===")
        subscriptions = manager.list_subscriptions()
        
        if not subscriptions:
            logger.warning("No active subscriptions found")
            return False
        
        for sub in subscriptions:
            sub_id = sub.get('id')
            expiration = sub.get('expirationDateTime')
            resource = sub.get('resource')
            
            logger.info(f"\nSubscription ID: {sub_id}")
            logger.info(f"  Resource: {resource}")
            logger.info(f"  Current Expiration: {expiration}")
            
            # Calculate days until expiry
            try:
                from src.utils.timezone_utils import parse_sharepoint_timestamp, get_aest_now
                exp_dt = parse_sharepoint_timestamp(expiration)
                time_until_expiry = exp_dt - get_aest_now()
                logger.info(f"  Days until expiry: {time_until_expiry.days}")
            except Exception as e:
                logger.warning(f"  Could not calculate expiry: {e}")
            
            # Test renewal
            logger.info("\n=== Testing Renewal ===")
            logger.info(f"Attempting to renew subscription: {sub_id}")
            
            renewed = manager.renew_subscription(sub_id)
            
            if renewed:
                logger.info(f"✓ Successfully renewed subscription!")
                logger.info(f"  New Expiration: {renewed.get('expirationDateTime')}")
                
                # Verify the renewal worked
                logger.info("\n=== Verifying Renewal ===")
                updated_subs = manager.list_subscriptions()
                for updated_sub in updated_subs:
                    if updated_sub.get('id') == sub_id:
                        new_expiration = updated_sub.get('expirationDateTime')
                        logger.info(f"✓ Confirmed new expiration: {new_expiration}")
                        
                        # Calculate new days until expiry
                        try:
                            new_exp_dt = parse_sharepoint_timestamp(new_expiration)
                            new_time_until_expiry = new_exp_dt - get_aest_now()
                            logger.info(f"  New days until expiry: {new_time_until_expiry.days}")
                        except Exception as e:
                            logger.warning(f"  Could not calculate new expiry: {e}")
                        break
            else:
                logger.error(f"✗ Failed to renew subscription: {sub_id}")
                return False
            
            # Only test one subscription
            break
        
        logger.info("\n=== Renewal Test Complete ===")
        return True
        
    except Exception as e:
        logger.error(f"Error during renewal test: {e}")
        return False


if __name__ == '__main__':
    success = test_subscription_renewal()
    sys.exit(0 if success else 1)