from dotenv import load_dotenv
import os
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from langchain.tools import Tool, StructuredTool
import requests
from langchain_community.tools import DuckDuckGoSearchRun
from duckduckgo_search import DDGS

load_dotenv()

# Remove the FirecrawlTool class and replace with this:


def duckduckgo_search(query, max_results=5):
    """
    Perform a web search using DuckDuckGo

    :param query: Search query string
    :param max_results: Maximum number of results to return
    :return: Concatenated search results as a string
    """
    try:
        with DDGS() as ddgs:
            results = [r for r in ddgs.text(query, max_results=max_results)]

        # Compile results into a readable string
        result_text = ""
        for result in results:
            result_text += f"Title: {result.get('title', 'N/A')}\n"
            result_text += f"Link: {result.get('href', 'N/A')}\n"
            result_text += f"Snippet: {result.get('body', 'N/A')}\n\n"

        return result_text.strip() or "No results found."

    except Exception as e:
        return f"Search error: {str(e)}"


# Initialize DuckDuckGo search tool
search_tool = Tool(
    name="search",
    func=duckduckgo_search,
    description="Recherche sur le web pour obtenir des informations. Utilise cet outil pour trouver des informations sur les entreprises.",
)


def get_google_sheets_client():
    """Obtenir un client Google Sheets authentifié"""
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
    return gspread.authorize(creds)


def read_sheet_data(dummy_param=""):
    """Lire les données du Google Sheet"""
    try:
        client = get_google_sheets_client()
        # Remplacez 'Votre_Nom_de_Feuille' par le nom réel de votre feuille
        sheet = client.open("entreprises_recherche_secteur").sheet1

        # Récupérer toutes les valeurs
        data = sheet.get_all_records()

        # Transformer les données pour correspondre à votre structure
        companies = []
        for index, row in enumerate(
            data, start=2
        ):  # start=2 car les feuilles Google commencent à la ligne 2
            companies.append(
                {
                    "row_index": index,
                    "id": row.get("identifiant", ""),
                    "name": row.get("raison_sociale", ""),
                    "business_capital": row.get("CAPITAL SOCIAL", ""),
                    "country": row.get("Pays recodé", ""),
                    "sector": row.get("Secteur", ""),
                    "description": row.get("Description", ""),
                    "source 1": row.get("Source 1", "").split(","),
                    "sources 2": row.get("Source 2", "").split(","),
                    "Niveau_de_confiance": row.get("Niveau de confiance", ""),
                    # Ajoutez d'autres colonnes selon votre structure
                }
            )

        return {"companies": companies}
    except Exception as e:
        print(f"Erreur lors de la lecture du Google Sheet: {e}")
        return None


def update_sheet_data(row_index, sector, description, sources=None, confidence=None):
    """Mettre à jour les données d'une entreprise"""
    try:
        client = get_google_sheets_client()
        # Remplacez 'Votre_Nom_de_Feuille' par le nom réel de votre feuille
        sheet = client.open("entreprises_recherche_secteur").sheet1

        # Update sector and description
        sheet.update_cell(row_index, sheet.find("Secteur").col, sector)
        sheet.update_cell(row_index, sheet.find("Description").col, description)

        # Update sources (first two if available)
        if sources and isinstance(sources, list):
            for i, source in enumerate(sources[:2]):  # Only first two sources
                col_name = f"Source {i + 1}"
                if sheet.find(col_name):  # Check if column exists
                    sheet.update_cell(row_index, sheet.find(col_name).col, source)

        # Update confidence level
        if confidence is not None and sheet.find("Niveau de confiance"):
            sheet.update_cell(
                row_index, sheet.find("Niveau de confiance").col, str(confidence)
            )

        return "Mise à jour réussie"
    except Exception as e:
        print(f"Erreur lors de la mise à jour du Google Sheet: {e}")
        return None


# Outils pour Google Sheets
read_google_sheet = StructuredTool(
    name="read_sheet_data",
    func=read_sheet_data,
    description="Lit les données d'entreprises depuis un Google Sheet.",
    args_schema=None,
)

update_google_sheet = StructuredTool(
    name="update_sheet_data",
    func=update_sheet_data,
    description="Met à jour les données sectorielles d'une entreprise dans un Google Sheet.",
    args_schema=None,
)
