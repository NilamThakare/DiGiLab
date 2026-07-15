import requests

# URL of the /check_expiry route
url = "http://127.0.0.1:5000/check_expiry"

try:
    response = requests.get(url)
    if response.status_code == 200:
        print("Expiry check completed. WhatsApp messages sent.")
    else:
        print(f"Failed to call expiry check. Status code: {response.status_code}")
except Exception as e:
    print(f"An error occurred: {e}")
