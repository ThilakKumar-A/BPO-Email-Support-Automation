"""
One-time script to generate a Google OAuth refresh token.

Usage:
1. Create a client_secret.json file from Google Cloud Console
2. Run this script: python get_refresh_token.py
3. Complete the OAuth flow in your browser
4. Copy the refresh token to your .env file

IMPORTANT: This script uses access_type='offline' and prompt='consent'
to ensure Google provides a refresh token that can be used indefinitely.
"""

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]

def main():
    print("Starting OAuth flow...")
    print("Make sure you have client_secret.json in the project root.")
    print("\nIMPORTANT: Add this redirect URI to your Google Cloud Console OAuth credentials:")
    print("http://localhost:8080/")
    print("\nGo to: https://console.cloud.google.com/apis/credentials")
    print("Edit your OAuth 2.0 client and add the above URI to 'Authorized redirect URIs'\n")
    
    flow = InstalledAppFlow.from_client_secrets_file(
        "client_secret.json",
        SCOPES
    )
    
    # CRITICAL: access_type='offline' ensures we get a refresh token
    # prompt='consent' forces the consent screen to ensure refresh token is provided
    creds = flow.run_local_server(
        port=8080,
        access_type='offline',
        prompt='consent'
    )
    
    print("\n" + "="*60)
    print("OAuth completed successfully!")
    print("="*60)
    print(f"\nAccess Token:\n{creds.token}")
    print(f"\nRefresh Token:\n{creds.refresh_token}")
    print("\n" + "="*60)
    print("Copy the refresh token to your .env file as:")
    print("GOOGLE_REFRESH_TOKEN=<your_refresh_token>")
    print("="*60)

if __name__ == "__main__":
    main()
