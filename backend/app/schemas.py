from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    session_uuid: str = Field(min_length=1, max_length=20)

class ChatSessionRequest(BaseModel):
    session_uuid: str = Field(min_length=1, max_length=36)
    user_uuid: Optional[str] = Field(default=None, min_length=1, max_length=64)

class ChatSessionResponse(BaseModel):
    id: int
    session_uuid: str
    user_uuid: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

class MessageResponse(BaseModel):
    content: str
    type: str
    session_uuid: str

Lang = Literal["en", "sk", "uk"]

class FlightInfo(BaseModel):
    number: Optional[str] = None
    date: Optional[str] = Field(default=None, description="YYYY-MM-DD")
    # "from" is a Python keyword, so the field is named from_ and read/written as "from"
    from_: Optional[str] = Field(default=None, alias="from")
    to: Optional[str] = None
    disruption: Optional[Literal["delayed", "cancelled"]] = None
    arrival_delay_hours: Optional[float] = Field(default=None, ge=0)

    model_config = ConfigDict(populate_by_name=True)

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    lang: Lang = "en"
    flight: Optional[FlightInfo] = None
    session_uuid: Optional[str] = Field(default=None, min_length=1, max_length=36)

class SourceItem(BaseModel):
    id: str = Field(description="Number used for inline citations in answer, e.g. '1' for [1]")
    title: str = Field(description="Title of the source as given by the tool")
    url: str = Field(description="Exact URL as returned by a tool in this conversation. Never invent.")
    last_updated: str = Field(default="", description="YYYY-MM-DD from the source, or empty if unknown")
    attribution: str = Field(default="", description="License/attribution, e.g. 'EUR-Lex, © European Union'")
    confidence: Literal["high", "medium", "low"] = Field(description="How reliable and current this source is for the claim")
    authority: Literal["official", "secondary"] = Field(description="official = airport, authority, EU legal text, airline, transport operator; everything else = secondary")
    kind: Literal["legal", "operational", "general"] = Field(default="general", description="legal = law; operational = airport/airline/transport facts; general = anything else")

class AskResponse(BaseModel):
    answer: str = Field(description="Passenger-facing answer with inline citations like [1]. No Sources block inside.")
    status: Literal["answered", "unknown", "conflict", "refused"] = Field(description="answered = backed by sources; unknown = no evidence; conflict = sources disagree; refused = request refused")
    lang: str = Field(description="ISO 639-1 code of the answer language")
    sources: list[SourceItem] = Field(default_factory=list, description="Sources actually retrieved and cited in answer")
    fallback_contact: Optional[str] = Field(default=None, description="Who can confirm when status is unknown or conflict, e.g. 'Airport information desk'")
    guard: Optional[str] = Field(default=None, description="Set when a manipulation or prompt-injection attempt was detected: short reason")
    coverage: Optional[Literal["good", "partial", "none"]] = Field(default=None, description="How well the sources cover this question for this airport")
    coverage_note: Optional[str] = Field(default=None, description="What exactly is not covered, if coverage is partial or none")
    ask_for: Optional[list[Literal["flight_date"]]] = Field(default=None, description="['flight_date'] if the flight date is needed to answer precisely")

class CommunityPostRequest(BaseModel):
    # Whitespace is stripped before the length check: a post of only spaces is rejected with 422
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)
    # 3-letter IATA code, e.g. "KSC"
    airport: str = Field(pattern=r"^[A-Za-z]{3}$")
    user_uuid: Optional[str] = Field(default=None, min_length=1, max_length=64)

class CommunityPostResponse(BaseModel):
    text: str
    airport: str
    posted_at: str

# ---------- Personal timeline (POST /timeline) ----------

class TimelineRequest(BaseModel):
    flight: FlightInfo = Field(description="number is required; date (YYYY-MM-DD) defaults to today at the departure airport")
    lang: Lang = "en"

# What the model collects with its tools. Every fact points to a source by id; code checks the receipts
# and does all the arithmetic (countdown, time at the gate, free time, what is open now).

class TimelineQueue(BaseModel):
    minutes: int = Field(ge=0, description="Waiting time at security in minutes, as written in a passenger report")
    posted_at: str = Field(description="Time of that report exactly as shown by community_reports: 'YYYY-MM-DD HH:MM'")
    source_id: str

class TimelineService(BaseModel):
    name: str
    location: Literal["airside", "landside", "unknown"] = "unknown"
    opens: str = Field(default="", description="HH:MM local time, as in the source")
    closes: str = Field(default="", description="HH:MM local time, as in the source")
    days_note: str = Field(default="", description="Days or season the hours apply to, in the answer language, if the source says")
    source_id: str

class TimelineTransport(BaseModel):
    mode: str = Field(description="bus, train, tram, taxi... in the answer language")
    line: str = ""
    destination: str = Field(default="", description="Where it goes, e.g. the city centre stop")
    duration_minutes: Optional[int] = Field(default=None, ge=0)
    note: str = Field(default="", description="Short note in the answer language, e.g. frequency or where to buy a ticket")
    source_id: str

class TimelineFacts(BaseModel):
    flight_number: str
    from_iata: str = ""
    to_iata: str = ""
    from_city: str = ""
    to_city: str = ""
    airport_timezone: str = Field(default="", description="IANA time zone of the departure airport, e.g. Europe/Bratislava")
    departure_local: str = Field(default="", description="Scheduled departure, local time: 'YYYY-MM-DD HH:MM'")
    departure_estimated_local: str = Field(default="", description="Estimated departure if a source gives a new time: 'YYYY-MM-DD HH:MM'")
    departure_kind: Literal["live", "schedule", "unknown"] = Field(default="unknown", description="live = current flight status page; schedule = timetable")
    departure_source_id: str = ""
    gate: str = ""
    gate_source_id: str = ""
    gate_close_minutes: Optional[int] = Field(default=None, ge=0, description="How many minutes before departure the gate closes (airline or airport rule)")
    gate_close_source_id: str = ""
    security_queue: Optional[TimelineQueue] = None
    services: list[TimelineService] = Field(default_factory=list)
    transport: list[TimelineTransport] = Field(default_factory=list)
    not_confirmed: list[str] = Field(default_factory=list, description="What could not be confirmed, short items in the answer language")
    sources: list[SourceItem] = Field(default_factory=list)
    lang: str = Field(description="ISO 639-1 code of the language of all texts")

class TimelineFlight(BaseModel):
    number: str
    from_iata: str = ""
    to_iata: str = ""
    from_city: str = ""
    to_city: str = ""
    timezone: str = ""
    departure_local: Optional[str] = Field(default=None, description="Scheduled departure, local ISO time")
    estimated_local: Optional[str] = Field(default=None, description="Estimated departure, local ISO time")
    kind: Literal["live", "schedule", "unknown"] = "unknown"
    source_id: Optional[str] = None
    gate: Optional[str] = None
    gate_source_id: Optional[str] = None

class TimelineQueueOut(BaseModel):
    minutes: int
    age_minutes: int = Field(description="How long ago the passenger posted it")
    source_id: str

class TimelineGate(BaseModel):
    be_at_gate_local: str = Field(description="HH:MM local: departure minus gate_close_minutes")
    gate_close_minutes: int
    source_id: str

class TimelineOpenService(BaseModel):
    name: str
    location: Literal["airside", "landside", "unknown"] = "unknown"
    until_local: str = Field(description="HH:MM local closing time")
    days_note: str = ""
    source_id: str

class TimelineResponse(BaseModel):
    status: Literal["answered", "unknown"] = Field(description="answered = departure time confirmed by a source")
    lang: str
    now_local: Optional[str] = Field(default=None, description="Current local time at the departure airport, ISO")
    flight: TimelineFlight
    minutes_to_departure: Optional[int] = None
    phase: Literal["before_departure", "departed", "unknown"] = "unknown"
    security_queue: Optional[TimelineQueueOut] = None
    gate: Optional[TimelineGate] = None
    free_minutes: Optional[int] = Field(default=None, description="Minutes left until the time at the gate, minus the security queue")
    open_now: list[TimelineOpenService] = Field(default_factory=list)
    transport: list[TimelineTransport] = Field(default_factory=list)
    not_confirmed: list[str] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list, description="Facts removed by the receipt check, as keys: departure, gate, gate_close, queue, service:<name>, transport:<line>")
    sources: list[SourceItem] = Field(default_factory=list)

# ---------- "Show to staff" card (POST /staff-card) ----------

class StaffCardRequest(BaseModel):
    session_uuid: str = Field(min_length=1, max_length=36)
    target_lang: Literal["sk", "en"] = Field(description="Language of the airport staff")
    lang: Lang = Field(description="Language of the passenger")
    # The question of the answer under which the button was pressed: the card is about this question only
    question: Optional[str] = Field(default=None, min_length=1, max_length=1000)
    flight: Optional[FlightInfo] = None

class StaffCardLine(BaseModel):
    target: str = Field(description="The sentence in the staff language")
    own: str = Field(description="The same sentence in the passenger's language")

class StaffCardDraft(BaseModel):
    """What the model returns: the lines only. Regulations are added by code from the session's receipts."""
    lines: list[StaffCardLine] = Field(description="3-6 short first-person sentences")

class StaffCardResponse(BaseModel):
    target_lang: str
    lines: list[StaffCardLine]
    regulations: list[str] = Field(default_factory=list, description="Regulation numbers like 261/2004 from this session's sources")
