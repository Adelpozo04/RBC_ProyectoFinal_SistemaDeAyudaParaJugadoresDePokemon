import requests
import time

class DataHtmlExtractor:
    """Descarga los datos de una wiki en formato de html. De momento solo sirve para Wikidex"""

    API_URL: str = "https://www.wikidex.net/api.php"
    REQUEST_TIMEOUT: int = 30
    CACHE_VERSION: int = 1
    session: requests.Session

    def __init__(self, session: requests.Session | None = None) -> None:
        """Crea el extractor y una sesión HTTP reutilizable."""
        self.session = session if session is not None else requests.Session()

    def get_page_html(self, page_title: str) -> str:
        """Solicita una página a la API de MediaWiki y devuelve su HTML.

        Los errores HTTP, de conexión, timeout y de estructura JSON se propagan
        para que el llamador pueda decidir cómo gestionarlos.
        """

        for attempt in range(5):
            response = self.session.get(
                self.API_URL,
                params={
                    "action": "wikidexpage",
                    "format": "json",
                    "formatversion": 2,
                    "title": page_title,
                },
                timeout=self.REQUEST_TIMEOUT,
            )

            if response.status_code == 429:
                wait = int(response.headers.get("Retry-After", 2 ** (attempt + 1)))
                print(f"Demasiadas peticiones. Esperando {wait} segundos...")
                time.sleep(wait)
                continue

            response.raise_for_status()
            break
        else:
            raise RuntimeError("Demasiadas peticiones a wikidex")

        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("La API de Wikidex debe devolver un objeto JSON")
        page = payload.get("wikidexpage")
        if not isinstance(page, dict) or not isinstance(page.get("text"), str):
            raise ValueError(
                f"La respuesta de Wikidex no contiene HTML para {page_title!r}"
            )
        return page["text"]