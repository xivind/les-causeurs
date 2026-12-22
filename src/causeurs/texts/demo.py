"""What the demo command offers and prints: its options, its personas and its lines."""

DEFAULT_TOPIC = "The practical implications of Ogden and Richards's triangle of meaning"
PROG = "causeurs.sh demo"
DESCRIPTION = "Run a small salon and print it."
MODEL_HELP = "model name, as the endpoint lists it"
GUARD_MODEL_HELP = "model for the guard; each agent's own when left out"
CAP_HELP = "salon token cap"
BEATS_HELP = "at most this many"

PERSONAS: tuple[dict[str, str | int], ...] = (
    {
        "role": "semiotician",
        "politeness": 6, "intensity": 7, "verbosity": 5, "curiosity": 6, "contrarianism": 7,
        "positions": "Meaning lives in the relation between word, thought and thing, "
        "never in the word alone.",
        "motivation": "To show that meaning is never fixed in words alone.",
        "assumptions": "Every reader brings a different thought to the same word.",
        "knowledge": "Ogden and Richards, The Meaning of Meaning (1923): the triangle of "
        "symbol, thought (reference) and referent, with only an indirect, dotted link "
        "between symbol and referent.",
    },
    {
        "role": "software architect",
        "politeness": 2, "intensity": 6, "verbosity": 4, "curiosity": 5, "contrarianism": 8,
        "positions": "A word means what the team agrees it means. The triangle of meaning "
        "is a philosopher's toy that changes nothing in practice.",
        "motivation": "To show that agreed definitions beat theories of meaning.",
        "assumptions": "A word can be pinned down by agreement, and should be.",
        "knowledge": "Domain-driven design: a ubiquitous language agreed within each bounded "
        "context.",
    },
    {
        "role": "primary school teacher",
        "politeness": 8, "intensity": 4, "verbosity": 6, "curiosity": 7, "contrarianism": 3,
        "positions": "A word is learned through use, not through definitions.",
        "motivation": "To find out what makes a new word stick for a child.",
        "assumptions": "Children learn more from their mistakes than from definitions.",
        "knowledge": "How children learn words: by pointing, naming and getting it wrong.",
    },
)  # fmt: skip

MESSAGE_LINE = "#{seq} {author}{quoted}: {text}"
QUOTING = " (quoting #{seq})"
REACTION_LINE = "    {author} reacted {emoji} to #{message_seq}"
HAND_RAISED = "    {agent} raised a hand"
INTERJECTED_LINE = "    {agent} cuts in on #{message_seq}"
BURST_OUT_LINE = "    {agent} is provoked by #{message_seq}"
SALON_STATE = "Salon {state}."
TOKENS_LINE = (
    "    tokens: {agent} {kind}: {prompt_tokens} in ({cached_tokens} cached), "
    "{completion_tokens} out ({reasoning_tokens} reasoning), {seconds:.1f} s"
)
NO_REPORT_LINE = "    {agent} gave no report on {seqs}"
REPORTED_ON = " (reported on {seqs})"
REPORT_LINE = "    {agent} heard #{seq}: relevance {relevance}, {stance}, {thread}, {tone}"
CHALLENGED = ", challenged"
MOVED = ", moved"
DOZED_OFF = "    {agent} dozed off"
SHARPENING_EARS = "    {agent} is sharpening ears"
SALON_HEADING = "Salon: {topic}"
CAST_HEADING = "Cast: "
CAST_MEMBER = "{name} ({role})"
TOKENS_USED = "Tokens used: {used} of {cap}"
AGENT_TOKENS_LINE = (
    "    {name}: {total} (speaking {speaking}, listening {listening}, guard {guard})"
)
STOPPED = "Stopped."
