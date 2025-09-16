#!/usr/bin/env python3
"""
Initialize delta tokens for SharePoint sites to enable incremental change tracking.
This should be run once after initial data extraction to establish a baseline.
"""

import json
import requests
import sys
import logging
from pathlib import Path
from dotenv import load_dotenv
import os

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def initialize_delta_tokens():
    """Initialize delta tokens for all configured sites."""
    
    # Load environment variables
    env_path = Path(__file__).parent.parent / '.env'
    load_dotenv(env_path)
    
    # Initialize authenticator
    tenant_id = os.getenv('AZURE_TENANT_ID')
    client_id = os.getenv('AZURE_CLIENT_ID')
    client_secret = os.getenv('AZURE_CLIENT_SECRET')
    
    if not all([tenant_id, client_id, client_secret]):
        logger.error("Missing Azure credentials in .env file")
        return False
    
    authenticator = GraphAuthenticator(
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret
    )
    
    # Load subscriptions to get site IDs
    subscriptions_file = Path(__file__).parent / 'subscriptions.json'
    if not subscriptions_file.exists():
        logger.error("No subscriptions.json file found. Please create subscriptions first.")
        return False
    
    with open(subscriptions_file, 'r') as f:
        subscriptions = json.load(f)
    
    if not subscriptions:
        logger.error("No subscriptions found in subscriptions.json")
        return False
    
    # Get access token
    access_token = authenticator.get_access_token()
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Accept': 'application/json'
    }
    
    delta_tokens = {}
    
    for sub in subscriptions:
        resource = sub.get('resource', '')
        site_name = sub.get('site_name', 'Unknown')
        
        # Parse site ID from resource
        # Format: /sites/{site-id}/drive/root
        parts = resource.strip('/').split('/')
        if len(parts) >= 2 and parts[0] == 'sites':
            site_id = parts[1]
            logger.info(f"Initializing delta token for {site_name} (site_id: {site_id})")
            
            # Query delta to get initial token
            delta_url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drive/root/delta"
            
            try:
                response = requests.get(delta_url, headers=headers)
                
                if response.status_code == 200:
                    data = response.json()
                    items = data.get('value', [])
                    delta_link = data.get('@odata.deltaLink')
                    
                    if delta_link:
                        delta_tokens[site_id] = delta_link
                        logger.info(f"  ✓ Retrieved delta token for {site_name} ({len(items)} items in initial sync)")
                    else:
                        # May need to paginate through results
                        next_link = data.get('@odata.nextLink')
                        while next_link:
                            response = requests.get(next_link, headers=headers)
                            if response.status_code == 200:
                                data = response.json()
                                items.extend(data.get('value', []))
                                next_link = data.get('@odata.nextLink')
                                delta_link = data.get('@odata.deltaLink')
                                if delta_link:
                                    delta_tokens[site_id] = delta_link
                                    logger.info(f"  ✓ Retrieved delta token for {site_name} ({len(items)} total items)")
                                    break
                            else:
                                logger.error(f"  ✗ Failed to paginate delta query: {response.status_code}")
                                break
                else:
                    logger.error(f"  ✗ Delta query failed: {response.status_code} - {response.text}")
                    
            except Exception as e:
                logger.error(f"  ✗ Error getting delta token: {e}")
    
    # Save delta tokens
    if delta_tokens:
        delta_tokens_file = Path(__file__).parent / 'delta_tokens.json'
        with open(delta_tokens_file, 'w') as f:
            json.dump(delta_tokens, f, indent=2)
        
        logger.info(f"\n✓ Successfully initialized {len(delta_tokens)} delta token(s)")
        logger.info(f"  Saved to: {delta_tokens_file}")
        logger.info("\nYour webhook system is now ready to track incremental changes!")
        logger.info("Future document changes will be processed automatically.")
        return True
    else:
        logger.error("\n✗ No delta tokens were initialized")
        return False


if __name__ == '__main__':
    success = initialize_delta_tokens()
    sys.exit(0 if success else 1)