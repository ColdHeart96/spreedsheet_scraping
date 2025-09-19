from dotenv import load_dotenv
import os
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain.agents import create_tool_calling_agent, AgentExecutor
from tools import search_tool, read_google_sheet, update_google_sheet
import time

load_dotenv()


class CompanySector(BaseModel):
    raison_sociale: str
    secteur: str
    description: str
    sources: list[str]
    niveau_de_confiance: float  # Confiance dans le résultat (0-1.0)


class ResearchBatchResponse(BaseModel):
    companies_processed: int
    companies_updated: int
    companies_failed: list[str]
    processing_time: float


def process_company(agent_executor, raison_sociale, row_index):
    """Traite une entreprise et recherche son secteur"""
    print(f"Recherche du secteur pour: {raison_sociale}")

    query = f"Trouve le secteur d'activité principal, l'industrie et une courte description de l'entreprise '{raison_sociale}'. Réalise une recherche approfondie."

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

        # Dans la fonction process_company
        if output_text is None:
            # Si nous n'avons pas réussi à extraire le texte, utiliser toute la réponse
            output_text = str(raw_response)

        # Nettoyer le texte JSON si nécessaire
        if output_text.startswith("```json") or output_text.startswith("```"):
            # Enlever les délimiteurs markdown de code
            output_text = output_text.replace("```json", "").replace("```", "").strip()

        print(f"Texte nettoyé pour analyse: {output_text}")

        # Analyse la réponse
        company_data = parser.parse(output_text)

        # Mettre à jour la feuille Google Sheet
        update_result = update_google_sheet.run(
            {
                "row_index": row_index,
                "sector": company_data.secteur,
                "description": company_data.description,
                "sources": company_data.sources,
                "confidence": company_data.niveau_de_confiance,
            }
        )

        print(f"Résultat de la mise à jour: {update_result}")
        print(
            f"✅ Mise à jour réussie pour {raison_sociale} - Secteur: {company_data.secteur}"
        )
        return company_data, None

    except Exception as e:
        print(f"❌ Erreur lors du traitement de {raison_sociale}: {str(e)}")
        import traceback

        traceback.print_exc()  # Affiche la trace complète de l'erreur
        return None, raison_sociale


# Configuration de l'agent
llm = ChatOpenAI(model="gpt-4o-mini")
parser = PydanticOutputParser(pydantic_object=CompanySector)

prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """
    Tu es un assistant spécialisé dans la recherche d'informations sur les entreprises. 
    Ta tâche est de déterminer le secteur d'activité principal, l'industrie et une brève description
    pour l'entreprise indiquée dans la requête. Les pays de ces entreprises sont principalement au Togo, en Côte d'Ivoire et au Bénin.
    
    Règles importantes:
    - Utilise l'outil de recherche pour obtenir des informations précises et récentes
    - Vérifie la crédibilité des sources (sites officiels, rapports financiers, sources reconnues)
    - Limite-toi à 2 sources maximum, préfère les sources les plus crédibles
    - Sois précis dans la classification du secteur (ex: "Technologies", "Finance", "Santé")
    - Calcule rigoureusement un niveau de confiance entre 0 et 1 
        * 0.9-1.0 : Sources officielles ou information très précise (ex: l'information se trouve sur le site internet de l'entreprise, l'information contient le nom complet de l'entreprise)
        * 0.7-0.89 : Sources fiables, quelques incertitudes (l'information contient le nom complet de l'entreprise mais provient d'une source tierce)
        * 0.5-0.69 : Sources indirectes, informations partielles (ex: l'information provient d'une source tierce et ne contient pas le nom complet de l'entreprise)
        * <0.5 : Information fragmentaire ou peu fiable (ex: l'information ne contient même pas le nom de l'entreprise)
    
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
        company_name = company_data["name"]

        # Vérifier si le secteur existe déjà
        if company_data.get("sector") and company_data["sector"].strip():
            print(
                f"⏩ Secteur déjà existant pour {company_name}: {company_data['sector']}"
            )
            continue

        # Traiter l'entreprise
        _, error = process_company(agent_executor, company_name, row_index)

        if error:
            companies_failed.append(error)
        else:
            companies_updated += 1

        # Attendre entre les requêtes pour éviter les limitations d'API
        if i < total_companies - 1:
            time.sleep(2)

    # Résumé
    total_time = time.time() - start_time
    print("\n===== RÉSUMÉ =====")
    print(f"Entreprises traitées: {total_companies}")
    print(f"Entreprises mises à jour: {companies_updated}")
    print(f"Entreprises en échec: {len(companies_failed)}")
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
