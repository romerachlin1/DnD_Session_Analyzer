import requests
import os
import sys
import time

UPLOAD_URL = "http://localhost:8000/upload"
REPORT_URL = "http://localhost:8001/sessions"

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def print_header():
    print("="*50)
    print("      D&D SESSION ANALYZER - CLI")
    print("="*50)

def upload_video():
    print("\n--- UPLOAD VIDEO ---")
    file_path = input("Enter the full path to your file (drag & drop here): ").strip()
    if file_path.startswith('"') and file_path.endswith('"'):
        file_path = file_path[1:-1]

    if not os.path.exists(file_path):
        print(f"Error: File not found at {file_path}")
        return

    print("Uploading... please wait...")
    try:
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post(UPLOAD_URL, files=files)
        
        if response.status_code == 200:
            data = response.json()
            print(f"Success! Session ID: {data['session_id']}")
            print("The system is now processing your file. Check back in a few minutes.")
        else:
            print(f"Failed: {response.text}")
    except Exception as e:
        print(f"Connection Error: Is Docker running? ({e})")

def list_sessions():
    print("\n--- RECENT SESSIONS ---")
    try:
        response = requests.get(REPORT_URL)
        if response.status_code == 200:
            sessions = response.json()
            if not sessions:
                print("No sessions found.")
                return

            print(f"{'ID':<66} | {'Date':<24} | {'Status':<12} | {'Filename'}")
            print("-" * 140)
            for s in sessions:
                raw_date = str(s.get('created_at', 'N/A'))
                clean_date = raw_date.replace('T', ' ')[:16] + " UTC"
                print(f"{s['session_id']:<66} | {clean_date:<24} | {s['status']:<12} | {s['filename']}")
        else:
            print(f"Error fetching list: {response.text}")
    except Exception as e:
        print(f"Connection Error: Is Docker running? ({e})")

def view_report():
    print("\n--- VIEW REPORT ---")
    session_id = input("Enter Session ID (copy from list above): ").strip()
    
    if not session_id:
        return

    url = f"{REPORT_URL}/{session_id}/report"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            clear_screen()
            print(response.text)
            input("\nPress Enter to return to menu...")
        else:
            print(f"Error: {response.text}")
    except Exception as e:
        print(f"Connection Error: {e}")

def delete_session():
    print("\n--- DELETE SESSION ---")
    session_id = input("Enter Session ID to DELETE (this cannot be undone): ").strip()
    
    if not session_id: return

    confirm = input(f"Are you sure you want to delete {session_id[:8]}...? (y/n): ").lower()
    if confirm != 'y': return

    url = f"{REPORT_URL}/{session_id}"
    try:
        response = requests.delete(url)
        if response.status_code == 200:
            print(f"Successfully deleted session.")
        else:
            print(f"Error: {response.text}")
    except Exception as e:
        print(f"Connection Error: {e}")

def main():
    while True:
        print_header()
        print("1. Upload New Session")
        print("2. List All Sessions")
        print("3. View Detailed Report")
        print("4. Delete Session")
        print("5. Quit")
        
        choice = input("\nSelect an option: ").strip().lower()
        
        if choice == '1':
            upload_video()
            input("\nPress Enter to continue...")
        elif choice == '2':
            list_sessions()
            input("\nPress Enter to continue...")
        elif choice == '3':
            view_report()
        elif choice == '4':
            delete_session()
            input("\nPress Enter to continue...")
        elif choice == '5':
            print("Goodbye!")
            sys.exit(0)
        else:
            print("Invalid option.")
            time.sleep(1)
        
        clear_screen()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGoodbye!")