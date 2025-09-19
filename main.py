from dotenv import load_dotenv
import os
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain.output_parsers import PydanticOutputParser
from langchain.agents import create_tool_calling_agent, AgentExecutor
from tools import search_tool, read_google_sheet, update_google_sheet
import time
from typing import Optional

load_dotenv()


class CompanyLeadership(BaseModel):
    entreprise: str
    secteur_activite: str
    sources_secteur: list[str]
    note_source_secteur: float  # Note de fiabilité des sources secteur (0-1.0)
    ceo: Optional[str] = None
    pdg: Optional[str] = None
    dg: Optional[str] = None
    dga: Optional[str] = None
    daf: Optional[str] = None
    sources_postes: list[str]
    note_source_postes: float  # Note de fiabilité des sources dirigeants (0-1.0)


class ResearchBatchResponse(BaseModel):
    companies_processed: int
    companies_updated: int
    companies_failed: list[str]
    processing_time: float


def process_company(agent_executor, entreprise, sigle, row_index):
    """Traite une entreprise et recherche son secteur d'activité et ses dirigeants"""
    print(f"Recherche des informations pour: {entreprise} ({sigle})")

    # Construire la requête en incluant le sigle si disponible
    company_identifier = f"{entreprise}"
    if sigle and sigle.strip():
        company_identifier += f" ({sigle})"

    query = f"""
    Recherche des informations détaillées sur l'entreprise '{company_identifier}':
    1. Secteur d'activité principal et industrie
    2. Dirigeants actuels avec leurs postes exacts:
       - CEO (Chief Executive Officer / Directeur Général)
       - PDG (Président Directeur Général)
       - DG (Directeur Général si différent du CEO/PDG)
       - DGA (Directeur Général Adjoint)
       - DAF (Directeur Administratif et Financier)
    
    Privilégie les sources officielles (sites web de l'entreprise, rapports annuels, communiqués de presse).
    Les pays de ces entreprises sont principalement en Afrique de l'Ouest (Togo, Côte d'Ivoire, Bénin).
    """

    try:
        start_time = time.time()
        raw_response = agent_executor.invoke({"query": query})
        processing_time = time.time() - start_time

        # Afficher la réponse brute pour débugger
        print(f"Type de réponse: {type(raw_response)}")
        print(f"Contenu de raw_response: {raw_response}")

        # Déterminer le format de la réponse et extraire le texte en conséquence
        output_text = None

        if isinstance(raw_response, dict):
            if "output" in raw_response:
                output = raw_response["output"]
                if isinstance(output, list) and len(output) > 0:
                    if isinstance(output[0], dict) and "text" in output[0]:
                        output_text = output[0]["text"]
                    else:
                        output_text = str(output[0])
                else:
                    output_text = str(output)
            elif (
                "return_values" in raw_response
                and "output" in raw_response["return_values"]
            ):
                output_text = raw_response["return_values"]["output"]

        if output_text is None:
            output_text = str(raw_response)

        # Nettoyer le texte JSON si nécessaire
        if output_text.startswith("```json") or output_text.startswith("```"):
            output_text = output_text.replace("```json", "").replace("```", "").strip()

        print(f"Texte nettoyé pour analyse: {output_text}")

        # Analyse la réponse
        company_data = parser.parse(output_text)

        # Mettre à jour la feuille Google Sheet
        update_result = update_google_sheet.run(
            {
                "row_index": row_index,
                "secteur_activite": company_data.secteur_activite,
                "sources_secteur": company_data.sources_secteur,
                "note_source_secteur": company_data.note_source_secteur,
                "ceo": company_data.ceo,
                "pdg": company_data.pdg,
                "dg": company_data.dg,
                "dga": company_data.dga,
                "daf": company_data.daf,
                "sources_postes": company_data.sources_postes,
                "note_source_postes": company_data.note_source_postes,
            }
        )

        print(f"Résultat de la mise à jour: {update_result}")
        print(f"✅ Mise à jour réussie pour {entreprise}")
        print(f"   Secteur: {company_data.secteur_activite}")
        print(f"   Dirigeants trouvés: CEO={company_data.ceo}, PDG={company_data.pdg}, DG={company_data.dg}, DGA={company_data.dga}, DAF={company_data.daf}")
        
        return company_data, None

    except Exception as e:
        print(f"❌ Erreur lors du traitement de {entreprise}: {str(e)}")
        import traceback
        traceback.print_exc()
        return None, entreprise


# Configuration de l'agent
llm = ChatOpenAI(model="gpt-4o-mini")
parser = PydanticOutputParser(pydantic_object=CompanyLeadership)

prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
    Tu es un assistant spécialisé dans la recherche d'informations sur les entreprises et leurs dirigeants. 
    Ta tâche est de déterminer le secteur d'activité principal ET identifier les dirigeants actuels
    pour l'entreprise indiquée dans la requête. 
    
    Les pays de ces entreprises sont principalement en Afrique de l'Ouest (Togo, Côte d'Ivoire, Bénin).
    
    Règles importantes pour le SECTEUR D'ACTIVITÉ:
    - Utilise l'outil de recherche pour obtenir des informations précises et récentes
    - Vérifie la crédibilité des sources (sites officiels, rapports financiers, sources reconnues)
    - Limite-toi à 2 sources maximum pour le secteur, préfère les sources les plus crédibles
    - Sois précis dans la classification du secteur (ex: "Technologies", "Finance", "Banque", "Télécommunications", "Agriculture")
    
    Règles importantes pour les DIRIGEANTS:
    - Recherche spécifiquement les postes suivants avec les noms actuels:
      * CEO (Chief Executive Officer / Directeur Général)
      * PDG (Président Directeur Général)  
      * DG (Directeur Général si différent du CEO/PDG)
      * DGA (Directeur Général Adjoint)
      * DAF (Directeur Administratif et Financier)
    - Si un poste n'est pas trouvé, mets null
    - Privilégie les informations les plus récentes (2023-2025)
    - Vérifie que les noms sont bien associés aux bons postes
    - Limite-toi à 2 sources maximum pour les dirigeants
    
    Calcul des NIVEAUX DE CONFIANCE (0-1.0):
    - 0.9-1.0 : Sources officielles (site web entreprise, rapports annuels, communiqués officiels)
    - 0.7-0.89 : Sources fiables tierces (presse économique reconnue, registres professionnels)
    - 0.5-0.69 : Sources indirectes (articles de presse générale, réseaux sociaux professionnels)
    - <0.5 : Information fragmentaire ou peu fiable
    
    Réponds dans ce format exact et ne fournis aucun autre texte:\n{format_instructions}
    """,
        ),
        ("placeholder", "{chat_history}"),
        ("human", "{query}"),
        ("placeholder", "{agent_scratchpad}"),
    ]
).partial(format_instructions=parser.get_format_instructions())

tools = [search_tool]
agent = create_tool_calling_agent(llm=llm, prompt=prompt, tools=tools)
agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)


def main():
    # Lire les données du Google Sheet
    print("Lecture du Google Sheet...")
    sheet_data = read_google_sheet.run("")

    if not sheet_data or not sheet_data.get("companies"):
        print("Aucune entreprise trouvée dans le Google Sheet ou erreur de lecture.")
        return

    companies = sheet_data["companies"]
    total_companies = len(companies)
    print(f"Nombre total d'entreprises à traiter: {total_companies}")

    # Variables pour suivi
    companies_updated = 0
    companies_failed = []
    start_time = time.time()

    # Traiter chaque entreprise
    for i, company_data in enumerate(companies):
        row_index = company_data["row_index"]
        entreprise = company_data["entreprise"]
        sigle = company_data.get("sigle", "")

        # Vérifier si les données existent déjà
        if (company_data.get("secteur_activite") and 
            company_data["secteur_activite"].strip() and 
            (company_data.get("ceo") or company_data.get("pdg") or company_data.get("dg"))):
            print(f"⏩ Données déjà existantes pour {entreprise}")
            continue

        # Traiter l'entreprise
        _, error = process_company(agent_executor, entreprise, sigle, row_index)

        if error:
            companies_failed.append(error)
        else:
            companies_updated += 1

        # Attendre entre les requêtes pour éviter les limitations d'API
        if i < total_companies - 1:
            time.sleep(3)  # Augmenté à 3 secondes car on fait plus de recherches

    # Résumé
    total_time = time.time() - start_time
    print("\n===== RÉSUMÉ =====")
    print(f"Entreprises traitées: {total_companies}")
    print(f"Entreprises mises à jour: {companies_updated}")
    print(f"Entreprises en échec: {len(companies_failed)}")
    if companies_failed:
        print(f"Entreprises échouées: {', '.join(companies_failed)}")
    print(f"Temps total: {total_time:.2f} secondes")

    result = ResearchBatchResponse(
        companies_processed=total_companies,
        companies_updated=companies_updated,
        companies_failed=companies_failed,
        processing_time=total_time,
    )
    print(result)


if __name__ == "__main__":
    main()