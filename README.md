# Detekcja i prognozowanie anomalii w danych IAQ z użyciem LLM

Prototyp pobiera pomiary jakości powietrza wewnętrznego (IAQ), sprawdza je,
przekazuje do analizy przez AnythingLLM i tworzy prognozę na kolejny przedział
czasowy. Pomiary, analizy i prognozy są zapisywane lokalnie w plikach JSON.

## Wymagania

- Python 3.11 lub nowszy. Kod aplikacji korzysta wyłącznie z biblioteki standardowej.
- Uruchomiona osobna instancja AnythingLLM z dostępnym API deweloperskim.
- Dostawca i model LLM skonfigurowani w AnythingLLM oraz dostęp do ich usługi.
- Połączenie ze źródłem pomiarów Boston Public Schools.
- Możliwość zapisu w katalogu `data/`, tworzonym przez aplikację.

Rolę klienta API dostawcy usługi LLM pełni AnythingLLM. Aplikacja z tego
repozytorium komunikuje się z nim przez HTTP. Obie aplikacje mogą działać na
tej samej maszynie; w takim przypadku używany jest lokalny adres AnythingLLM.

```text
Aplikacja Python -> API AnythingLLM -> API dostawcy modelu LLM
```

## Uruchomienie — Windows / PowerShell

### 1. Pobierz repozytorium

```powershell
git clone https://github.com/Tarixxiv/magisterka.git
cd magisterka
python --version
```

Można też pobrać ZIP repozytorium z GitHub i rozpakować go. Dalsze polecenia
wykonujemy z katalogu zawierającego `workflow.py`. Wymagany jest Python 3.11
lub nowszy. Nie trzeba instalować dodatkowych bibliotek przez `pip`.

### 2. Przygotuj AnythingLLM

1. Zainstaluj i uruchom AnythingLLM zgodnie z jego instrukcją instalacji.
2. W ustawieniach LLM skonfiguruj dostawcę, jego klucz dostępu i model.
   Sprawdź w interfejsie AnythingLLM, czy wybrany model odpowiada na pytania.
3. W ustawieniach API deweloperskiego utwórz klucz API AnythingLLM.
   Jeżeli instalacja wymaga osobnego włączenia serwera API, włącz go.
4. Ustal adres API swojej instancji. Przykład konfiguracji poniżej używa
   `http://localhost:3001`; rzeczywisty port zależy od instalacji.
5. Pozostaw AnythingLLM uruchomione przez cały czas działania aplikacji Python.

Program sam tworzy nowy workspace i wątek konwersacji przy starcie.
Pełną treść dokumentów referencyjnych umieszcza w instrukcji systemowej
workspace. Dostawca i model muszą być ustawione jako domyślne w AnythingLLM;
program nie wybiera ich w kodzie.

Dokumentacja producenta:

- [Instalacja AnythingLLM na Windows](https://docs.anythingllm.com/installation-desktop/windows)
- [API i klucze dostępu](https://docs.anythingllm.com/features/api)
- Lista endpointów konkretnej instancji jest dostępna pod jej adresem `/api/docs`.

### 3. Uzupełnij konfigurację aplikacji

```powershell
Copy-Item .\.env.example .\.env
notepad .\.env
```

Polecenie kopiowania wykonaj przy pierwszej konfiguracji. Jeśli `.env` już
istnieje, edytuj go bez ponownego kopiowania szablonu.

```dotenv
ANYTHINGLLM_BASE_URL=http://localhost:3001
ANYTHINGLLM_API_KEY=TU_WSTAW_KLUCZ_API_ANYTHINGLLM
```

`ANYTHINGLLM_API_KEY` jest kluczem do AnythingLLM. Klucz dostawcy modelu
konfigurujemy osobno w AnythingLLM.

Adres powinien zawierać protokół, host i port, bez końcówek `/api`, `/api/v1`
lub `/api/docs`. Zmienne środowiskowe procesu mają pierwszeństwo przed `.env`.
Plik `.env` umieść obok `workflow.py`. Jest on pomijany przez Git.

### 4. Sprawdź połączenie z API AnythingLLM

```powershell
python -c "import os; from http_client import load_env; from context_manager import AnythingLLMClient; load_env(); c = AnythingLLMClient(os.environ.get('ANYTHINGLLM_BASE_URL', 'http://localhost:3001'), os.environ.get('ANYTHINGLLM_API_KEY', ''), timeout=10); r = c.http.request('GET', '/api/v1/workspaces'); assert isinstance(r.get('workspaces'), list), 'Unexpected API response'; print('AnythingLLM API: OK')"
```

Oczekiwany wynik: `AnythingLLM API: OK`. Ten odczyt sprawdza adres, klucz
i dostęp do listy workspace. Nie tworzy konwersacji ani nie wywołuje modelu.
Samo powodzenie tego sprawdzenia nie potwierdza jeszcze działania analizy LLM.

### 5. Uruchom pełny proces

```powershell
python workflow.py
```

Pierwszy wsad jest pobierany po inicjalizacji konwersacji. Następne cykle są
planowane co pięć minut. Każdy cykl czeka na zakończenie analizy, zapis analizy,
prognozę i zapis prognozy przed rozpoczęciem następnego.

Zatrzymanie programu: `Ctrl+C` w terminalu.

Kod obsługuje także układ z podfolderem `system_presentation`: wtedy z katalogu
nadrzędnego można użyć `python -m system_presentation.workflow`. Dla pokazanej
poniżej struktury repozytorium używamy `python workflow.py`.

## Oczekiwany rezultat

Po starcie w konsoli pojawia się ścieżka pliku konfiguracji nowej konwersacji.
Następnie program wypisuje raport walidacji. Dla poprawnego wsadu pojawiają się
komunikaty o zapisaniu analizy i prognozy oraz rekord JSON z polami:

```json
{
  "status": "completed",
  "measurement_id": "...",
  "analysis_sent": true,
  "analysis_id": "...",
  "forecast_id": "...",
  "target_window": {"start": "...", "end": "..."}
}
```

`completed` oznacza otrzymanie i zapis obu odpowiedzi. Nie jest oceną
trafności analizy ani prognozy. Dla wsadu niespełniającego walidacji program
zapisuje surowe pomiary, wypisuje `status: "rejected"` i przechodzi do kolejnego
cyklu bez wywoływania LLM. Raporty walidacji trafiają wyłącznie do konsoli.

Wyniki można odczytać poleceniami:

```powershell
python storage.py measurements
python storage.py results --kind analysis
python storage.py results --kind forecast
```

## Przepływ procesu

Oznaczenia w komentarzach `workflow.py` odpowiadają następującym krokom.
Wysyłanie i odbiór odpowiedzi HTTP realizowane są w jednym wywołaniu.

| Krok | Proces |
| --- | --- |
| 0 | Utwórz kontekst konwersacji i dołącz do niego dokumenty referencyjne. |
| 1 | Przygotuj żądanie o dane pomiarowe w oknie t. |
| 2–3 | Wyślij żądanie pobrania pomiarów i odbierz wsad danych IAQ wraz z metadanymi. |
| 4 | Sprawdź kompletność i spójność wsadu. |
| 5 | Zapisz pomiary wraz z metadanymi w historii pomiarów. |
| 6 | Prześlij pomiary IAQ i metadane dla okna t do analizy. |
| 7 | Dodaj zapytanie z pomiarami okna t do kontekstu. |
| 8–10 | Wyślij żądanie analizy, odbierz analizę dla okna t i dołącz ją do kontekstu; zapis historii wykonuje AnythingLLM. |
| 11 | Zapisz analizę w bazie wyników. |
| 12 | Przygotuj zapytanie o prognozę dla okna t+1 na bazie kontekstu. |
| 13–14 | Wyślij żądanie prognozy i odbierz prognozę dla okna t+1. |
| 15 | Zapisz prognozę w bazie wyników. |

Krok 0 wykonywany jest raz przy starcie programu. Kroki 1–15 powtarzają się
dla kolejnych wsadów. Okno `t` to przedział ostatnich pięciu minut
`[początek, koniec)`, a `t+1` to bezpośrednio następujące po nim pięć minut.
Granice przedziałów i pomiary zapisywane są w UTC.

Analizy korzystają ze wspólnego wątku konwersacji. Prognoza korzysta z nowego
wątku w tym samym workspace, do którego przekazywana jest tekstowa kopia
historii głównego wątku, obejmująca już analizę bieżącego wsadu. Pytanie
o prognozę i odpowiedź nie rozszerzają głównego wątku.

## Źródło i przygotowanie danych

Domyślne źródło to API `https://bostonschoolsiaq.terrabase.com`, szkoła
Boston Arts Academy (Ipswich St), identyfikator `9638`, czujnik `10748`
(`BAA-3-339CR`, sala 339, piętro 3). Parametry: CO₂, CO, PM2.5, PM10,
temperatura i wilgotność. Ustawienia znajdują się w `api_client.py`.

Klient pobiera historię z API i lokalnie wybiera rekordy z pięciominutowego
okna. Metadane są pobierane z bieżącego wykazu urządzeń. Walidacja wymaga
między innymi co najmniej jednego poprawnego odczytu każdego z sześciu
parametrów w tym oknie. Dane nie są uzupełniane ani interpolowane; jednostki
pozostają zgodne ze źródłem. Przekroczenie progu IAQ samo w sobie nie powoduje
odrzucenia liczbowego pomiaru — jego interpretacja należy do analizy.

## Struktura plików

```text
magisterka/
├── README.md
├── __init__.py
├── api_client.py
├── data_preparation.py
├── storage.py
├── context_manager.py
├── http_client.py
├── query_conversation.py
├── workflow.py
├── .env.example
├── .gitignore
└── reference_documents/
    ├── BPS Indoor Air Quality Monitoring and Response Action Plan.txt
    └── iaq_parameter_relationships.md
```

`workflow.py` pokazuje kolejność przetwarzania. `context_manager.py` zawiera
prompty i obsługę konwersacji z AnythingLLM. `api_client.py` pobiera pomiary,
`data_preparation.py` je sprawdza i formatuje, a `storage.py` zapisuje dokumenty.
`http_client.py` obsługuje HTTP i konfigurację. `query_conversation.py`
udostępnia osobne wywołania konwersacji na potrzeby diagnostyki.

Dokumenty referencyjne są wczytywane automatycznie z folderu `reference_documents` obok kodu.
Przekazujemy ich pełną treść jako kontekst referencyjny; ten wariant nie
uruchamia wyszukiwania RAG ani tworzenia embeddingów.

Podczas działania powstaje katalog:

```text
data/
├── storage/
│   ├── measurements/     # historia pomiarów: jeden dokument JSON na wsad
│   └── results/          # analizy i prognozy: osobne dokumenty JSON
└── conversations/        # konfiguracje konwersacji i kopie historii dla prognoz
    └── branches/
```

Oba rodzaje wyników wskazują dokument pomiarów przez `measurement_id`.
Prognoza zawiera dodatkowo `target_window`. Odpowiedź modelu znajduje się
w `response.textResponse`. Prompty wymagają pól `metric_status` (wartości
`normal`, `anomaly`, `unknown`), `anomalies` i `narrative`. Odpowiedź jest
zapisywana jako tekst bez parsowania i walidacji tego schematu; model może
dodać blok `<think>` przed JSON. Konwersacje i ich wątki są również przechowywane
w instancji AnythingLLM. Katalog `data/` i plik `.env` są pomijane przez Git;
repozytorium nie zawiera historii wcześniejszych uruchomień ani kluczy API.

## Diagnostyka

| Objaw | Co sprawdzić |
| --- | --- |
| Błąd importu lub brak `workflow.py` | Pobierz cały projekt i uruchom `python workflow.py` z katalogu zawierającego ten plik. |
| Brak klucza API | Uzupełnij `.env` i sprawdź nazwę `ANYTHINGLLM_API_KEY`. |
| HTTP 401/403 z AnythingLLM | Sprawdź klucz API AnythingLLM oraz jego uprawnienia. |
| Brak połączenia z AnythingLLM | Sprawdź, czy aplikacja i jej API działają, oraz adres i port. W razie błędu proxy sprawdź konfigurację sieci terminala. |
| Odczyt listy workspace działa, ale analiza nie | Sprawdź dostawcę, model i jego klucz w AnythingLLM, dostępność usługi, limit kontekstu i limit czasu żądania. |
| Wsad odrzucony | Odczytaj raport walidacji w konsoli; sprawdź obecność wszystkich parametrów i aktualność danych źródłowych. |
| Brak dokumentu referencyjnego | Pobierz cały projekt, włącznie z `reference_documents/`. |

Źródło pomiarów można sprawdzić osobno, bez AnythingLLM:

```powershell
python api_client.py --once
```

## Stan i ograniczenia prototypu

- Zweryfikowano 87 testów offline oraz dwa pełne cykle w odizolowanej kopii
  projektu z symulowanymi API. Test offline nie potwierdza dostępności
  zewnętrznego źródła ani modelu LLM w środowisku osoby uruchamiającej.
- Wywołania modelu mogą wykorzystać płatny limit dostawcy skonfigurowanego
  w AnythingLLM. Każdy poprawny wsad powoduje zapytanie o analizę i o prognozę.
- Nowe uruchomienie tworzy nową konwersację. Nie wznawia automatycznie
  niedokończonego cyklu i nie usuwa poprzednich workspace ani wątków.
- Błąd pobrania pomiarów pozwala przejść do następnego cyklu. Błąd LLM lub
  zapisu wyniku zatrzymuje program; wcześniej zapisane pomiary i analizy pozostają.
  Zapytania LLM nie są automatycznie ponawiane po timeout.
- Długie przetwarzanie opóźnia następny odczyt. Po długiej przerwie harmonogram
  raportuje pominięte okna, bez automatycznego odtwarzania historii pomiarów.
- Dokumenty i historia muszą mieścić się w kontekście wybranego modelu.
  AnythingLLM otrzymuje limit historii `openAiHistory=20`; aplikacja nie liczy
  tokenów i nie gwarantuje przekazania całej dotychczasowej konwersacji do modelu.
- Dokument BPS zawiera historyczny plan zajęć 2025–2026. Nie traktujemy go
  jako potwierdzenia aktualnych godzin pracy ani obecności osób.
- Program nie realizuje obecnie automatycznego zakończenia pracy o godzinie
  zamknięcia obiektu ani automatycznej oceny trafności prognoz.
