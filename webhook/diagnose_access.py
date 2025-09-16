#!/usr/bin/env python3
"""
Diagnose SharePoint access issues for webhook notifications.
"""

import os
import sys
import json
import requests
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from src.extractors.sharepoint_extractor import SharePointExtractor

# Load environment
load_dotenv(Path(__file__).parent.parent / '.env')

def diagnose_sharepoint_access():
    """Diagnose why webhook can't find documents that extractor can access."""
    
    print("=" * 60)
    print("SHAREPOINT ACCESS DIAGNOSTIC")
    print("=" * 60)
    
    # Initialize authenticator
    auth = GraphAuthenticator(
        tenant_id=os.getenv('AZURE_TENANT_ID'),
        client_id=os.getenv('AZURE_CLIENT_ID'),
        client_secret=os.getenv('AZURE_CLIENT_SECRET')
    )
    
    site_url = 'https://netorgft17827340.sharepoint.com/sites/inlogic.com.au'
    site_id = 'netorgft17827340.sharepoint.com,2a23b9b1-2002-4338-854d-f11202969719,d3eb5378-cd7b-4b2a-9936-301fc116052e'
    
    headers = {
        'Authorization': f'Bearer {auth.get_access_token()}',
        'Content-Type': 'application/json'
    }
    
    # Test 1: Check all drives
    print("\n1. CHECKING ALL DRIVES IN SITE")
    print("-" * 40)
    drives_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/drives'
    response = requests.get(drives_url, headers=headers)
    
    if response.status_code == 200:
        drives = response.json().get('value', [])
        print(f"Found {len(drives)} drive(s):")
        
        for drive in drives:
            drive_id = drive.get('id')
            drive_name = drive.get('name')
            drive_type = drive.get('driveType', 'unknown')
            
            print(f"\n  Drive: {drive_name}")
            print(f"    ID: {drive_id}")
            print(f"    Type: {drive_type}")
            print(f"    Web URL: {drive.get('webUrl')}")
            
            # Check root children for each drive
            children_url = f'https://graph.microsoft.com/v1.0/drives/{drive_id}/root/children'
            children_response = requests.get(children_url, headers=headers)
            
            if children_response.status_code == 200:
                items = children_response.json().get('value', [])
                print(f"    Root items: {len(items)}")
                
                # List first few items
                for item in items[:3]:
                    item_type = 'folder' if item.get('folder') else 'file'
                    print(f"      - [{item_type}] {item.get('name')}")
                    
                    # If it's General folder, check its contents
                    if item.get('name') == 'General' and item.get('folder'):
                        general_id = item.get('id')
                        general_url = f'https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{general_id}/children'
                        general_response = requests.get(general_url, headers=headers)
                        
                        if general_response.status_code == 200:
                            general_items = general_response.json().get('value', [])
                            print(f"        General folder contains {len(general_items)} items")
                            for g_item in general_items[:3]:
                                g_type = 'folder' if g_item.get('folder') else 'file'
                                print(f"          - [{g_type}] {g_item.get('name')}")
            else:
                print(f"    Error accessing root: {children_response.status_code}")
    else:
        print(f"Error getting drives: {response.status_code}")
        print(response.text)
    
    # Test 2: Try SharePoint Extractor
    print("\n2. TESTING SHAREPOINT EXTRACTOR")
    print("-" * 40)
    
    try:
        extractor = SharePointExtractor(
            authenticator=auth,
            enable_content_extraction=False
        )
        
        # Try to extract from root
        print(f"Extracting from site: {site_url}")
        result = extractor.extract(site_url, folder_paths=['/'], recursive=False)
        
        files = result.get('all_files', [])
        print(f"Extractor found {len(files)} files in root")
        
        # Show first few files
        for file_data in files[:3]:
            print(f"  - {file_data.get('title')}")
            print(f"    Path: {file_data.get('source')}")
            
    except Exception as e:
        print(f"Extractor error: {e}")
    
    # Test 3: Check Lists (SharePoint Lists might be different from Document Libraries)
    print("\n3. CHECKING SHAREPOINT LISTS")
    print("-" * 40)
    lists_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/lists'
    response = requests.get(lists_url, headers=headers)
    
    if response.status_code == 200:
        lists = response.json().get('value', [])
        print(f"Found {len(lists)} list(s):")
        
        for lst in lists[:5]:
            print(f"  - {lst.get('displayName')} (Template: {lst.get('list', {}).get('template', 'unknown')})")
            
            # Check if it's a document library (template = 'documentLibrary')
            if lst.get('list', {}).get('template') == 'documentLibrary':
                list_id = lst.get('id')
                items_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/lists/{list_id}/items?$expand=driveItem'
                items_response = requests.get(items_url, headers=headers)
                
                if items_response.status_code == 200:
                    items = items_response.json().get('value', [])
                    print(f"    Contains {len(items)} items")
                    for item in items[:2]:
                        drive_item = item.get('driveItem', {})
                        if drive_item:
                            print(f"      - {drive_item.get('name')}")
    else:
        print(f"Error getting lists: {response.status_code}")
    
    # Test 4: Check permissions
    print("\n4. CHECKING API PERMISSIONS")
    print("-" * 40)
    
    # Try to get site permissions
    perms_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/permissions'
    response = requests.get(perms_url, headers=headers)
    
    if response.status_code == 200:
        permissions = response.json().get('value', [])
        print(f"Site has {len(permissions)} permission entries")
    elif response.status_code == 403:
        print("❌ No permission to view site permissions (403 Forbidden)")
    else:
        print(f"Error checking permissions: {response.status_code}")
    
    # Test 5: Try different API endpoints
    print("\n5. TESTING ALTERNATE API ENDPOINTS")
    print("-" * 40)
    
    # Try /sites/{site-id}/drive (default document library)
    default_drive_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/drive'
    response = requests.get(default_drive_url, headers=headers)
    
    if response.status_code == 200:
        drive = response.json()
        print(f"Default drive: {drive.get('name')} (ID: {drive.get('id')})")
        
        # Try root children
        root_url = f'https://graph.microsoft.com/v1.0/sites/{site_id}/drive/root/children'
        root_response = requests.get(root_url, headers=headers)
        
        if root_response.status_code == 200:
            items = root_response.json().get('value', [])
            print(f"  Default drive root has {len(items)} items")
        else:
            print(f"  Error accessing default drive root: {root_response.status_code}")
    else:
        print(f"Error getting default drive: {response.status_code}")
    
    print("\n" + "=" * 60)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 60)

if __name__ == '__main__':
    diagnose_sharepoint_access()