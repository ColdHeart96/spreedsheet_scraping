from dotenv import load_dotenv
import os
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from langchain.tools import Tool, StructuredTool
import requests
from langchain_community.tools import DuckDuckGoSearchRun
from duckduckgo_search import DDGS

load_dotenv()


def duckduckgo_search(query, max_results=7):
    """
    Perform a web search using DuckDuckGo

    :param query: Search query string
    :param max_results: Maximum number of results to return (augmenté pour dirigeants)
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
    description="Recherche sur le web pour obtenir des informations sur les entreprises, leur secteur d'activité et leurs dirigeants. Utilise cet outil pour trouver des informations précises.",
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
    """Lire les données du Google Sheet avec la nouvelle structure"""
    try:
        client = get_google_sheets_client()
        sheet = client.open("Liste_1000_ETI").sheet1

        # Récupérer toutes les valeurs
        data = sheet.get_all_records()

        # Transformer les données pour correspondre à votre nouvelle structure
        companies = []
        for index, row in enumerate(
            data, start=2
        ):  # start=2 car les feuilles Google commencent à la ligne 2
            companies.append(
                {
                    "row_index": index,
                    "rang": row.get("RANG", ""),
                    "entreprise": row.get("ENTREPRISES", ""),  # Changé de "Entreprises" à "ENTREPRISES"
                    "sigle": row.get("SIGLE", ""),
                    "caht": row.get("CAHT", ""),
                    "rnet": row.get("RNET", ""),
                    "secteur_activite": row.get("Secteur d'activité", ""),
                    "source_1": row.get("Source 1", ""),
                    "source_2": row.get("Source 2", ""),
                    "note_source_secteur": row.get("Note source du secteur", ""),
                    "ceo": row.get("CEO", ""),
                    "pdg": row.get("PDG", ""),
                    "dg": row.get("DG", ""),
                    "dga": row.get("DGA", ""),
                    "daf": row.get("DAF", ""),
                    "sources_postes": row.get("Sources du / des postes", ""),
                    "note_source_postes": row.get("Note source du poste", ""),
                }
            )

        return {"companies": companies}
    except Exception as e:
        print(f"Erreur lors de la lecture du Google Sheet: {e}")
        return None


def update_sheet_data(
    row_index,
    secteur_activite=None,
    sources_secteur=None,
    note_source_secteur=None,
    ceo=None,
    pdg=None,
    dg=None,
    dga=None,
    daf=None,
    sources_postes=None,
    note_source_postes=None,
):
    """Mettre à jour les données d'une entreprise avec la nouvelle structure"""
    try:
        client = get_google_sheets_client()
        sheet = client.open("Liste_1000_ETI").sheet1

        # Obtenir les en-têtes pour trouver les colonnes
        headers = sheet.row_values(1)
        
        def get_column_index(column_name):
            """Obtenir l'index de colonne à partir du nom"""
            try:
                return headers.index(column_name) + 1
            except ValueError:
                print(f"Colonne '{column_name}' non trouvée")
                return None

        # Update secteur d'activité
        if secteur_activite:
            col_idx = get_column_index("Secteur d'activité")
            if col_idx:
                sheet.update_cell(row_index, col_idx, secteur_activite)

        # Update sources secteur (première et deuxième source)
        if sources_secteur and isinstance(sources_secteur, list):
            # Source 1
            if len(sources_secteur) > 0:
                col_idx = get_column_index("Source 1")
                if col_idx:
                    sheet.update_cell(row_index, col_idx, sources_secteur[0])
            
            # Source 2
            if len(sources_secteur) > 1:
                col_idx = get_column_index("Source 2")
                if col_idx:
                    sheet.update_cell(row_index, col_idx, sources_secteur[1])

        # Update note source secteur
        if note_source_secteur is not None:
            col_idx = get_column_index("Note source du secteur")
            if col_idx:
                sheet.update_cell(row_index, col_idx, str(note_source_secteur))

        # Update dirigeants
        dirigeants = {
            "CEO": ceo,
            "PDG": pdg,
            "DG": dg,
            "DGA": dga,
            "DAF": daf,
        }

        for poste, nom in dirigeants.items():
            if nom:
                col_idx = get_column_index(poste)
                if col_idx:
                    sheet.update_cell(row_index, col_idx, nom)

        # Update sources postes
        if sources_postes and isinstance(sources_postes, list):
            sources_text = ", ".join(sources_postes[:2])  # Max 2 sources
            col_idx = get_column_index("Sources du / des postes")
            if col_idx:
                sheet.update_cell(row_index, col_idx, sources_text)

        # Update note source postes
        if note_source_postes is not None:
            col_idx = get_column_index("Note source du poste")
            if col_idx:
                sheet.update_cell(row_index, col_idx, str(note_source_postes))

        return "Mise à jour réussie"
    except Exception as e:
        print(f"Erreur lors de la mise à jour du Google Sheet: {e}")
        import traceback
        traceback.print_exc()
        return f"Erreur: {str(e)}"


# Outils pour Google Sheets
read_google_sheet = StructuredTool(
    name="read_sheet_data",
    func=read_sheet_data,
    description="Lit les données d'entreprises depuis un Google Sheet avec la structure dirigeants.",
    args_schema=None,
)

update_google_sheet = StructuredTool(
    name="update_sheet_data",
    func=update_sheet_data,
    description="Met à jour les données sectorielles et dirigeants d'une entreprise dans un Google Sheet.",
    args_schema=None,
)