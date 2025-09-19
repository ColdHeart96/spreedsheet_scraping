#!/usr/bin/env python3

import gspread
from oauth2client.service_account import ServiceAccountCredentials

def test_google_sheets_connection():
    """Test la connexion à Google Sheets"""
    try:
        # Configuration des credentials
        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        
        print("📋 Test de connexion à Google Sheets...")
        
        # Authentification
        creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
        client = gspread.authorize(creds)
        print("✅ Authentification réussie!")
        
        # CHANGEZ ce nom par le nom exact de votre Google Sheet
        sheet_name = "Liste_1000_ETI"
        
        # Tentative d'ouverture du sheet
        sheet = client.open(sheet_name).sheet1
        print(f"✅ Connexion au sheet '{sheet_name}' réussie!")
        
        # Test de lecture des en-têtes
        headers = sheet.row_values(1)
        print(f"📊 En-têtes trouvés: {headers}")
        
        # Test de lecture des données
        data = sheet.get_all_records()
        print(f"📈 Nombre de lignes de données: {len(data)}")
        
        if len(data) > 0:
            print(f"🔍 Première ligne d'exemple: {data[0]}")
        
        return True
        
    except FileNotFoundError:
        print("❌ Fichier credentials.json non trouvé!")
        print("   → Téléchargez-le depuis Google Cloud Console")
        return False
        
    except Exception as e:
        print(f"❌ Erreur de connexion: {str(e)}")
        
        if "does not exist" in str(e):
            print("   → Vérifiez le nom exact de votre Google Sheet")
        elif "permission" in str(e).lower():
            print("   → Vérifiez que vous avez partagé le sheet avec le compte de service")
            print("   → L'email du compte de service se trouve dans credentials.json (champ 'client_email')")
        
        return False

if __name__ == "__main__":
    success = test_google_sheets_connection()
    if success:
        print("\n🎉 Configuration réussie! Vous pouvez lancer main.py")
    else:
        print("\n🔧 Vérifiez votre configuration avant de continuer")