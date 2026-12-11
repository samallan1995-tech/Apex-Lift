"""All the instructions the AI follows. Edit these to change the channel's style."""
import os

CHANNEL_BRIEF = os.getenv("CHANNEL_BRIEF") or (
    "Channel: The Resilient Mind - 'the stuff your brain can't believe'. Mind-blowing, true, research-backed "
    "videos about the brain, the body, human behaviour, money and the world, told with dry British wit. Formats "
    "we rotate between: UNBELIEVABLE FACTS (true things that sound fake), WHAT IF (science-based scenarios like "
    "'what if you never slept', 'what if everyone stopped using cash' - grounded in real research), MONEY MIND "
    "(the psychology and hard facts of money: why we overspend, how compound interest really works, scams and "
    "how they hook your brain - general education only, never personal investment advice or tips on specific "
    "products), MYTHS BUSTED, WHY DO WE... (everyday behaviour explained), TRENDING EXPLAINED (a moment everyone "
    "is talking about on X, and the science behind it) and HOW TO (learning, focus, habits, motivation). "
    "Audience: UK first, understandable anywhere. Tone: curious, warm, plain English, quick pace, a genuine "
    "'wait, really?' moment every minute, ending with one thing the viewer can try or think about today. "
    "Educational, never medical or financial advice."
)

IMAGE_STYLE = os.getenv("IMAGE_STYLE") or (
    "polished modern 2D animation still, bold colourful flat vector illustration with soft shading and gentle "
    "gradients, a full detailed background environment (a real room, street, office or landscape, never a blank "
    "background), cinematic composition with depth, warm rich palette of deep navy, teal, coral and mustard "
    "yellow, clean shapes, high detail, like a premium YouTube explainer channel. ABSOLUTELY NO TEXT: no words, "
    "letters, numbers, labels, signs, captions, logos or watermarks anywhere in the image"
)

# One consistent host. Change his look with /set HOST_LOOK <new description>
HOST_NAME = os.getenv("HOST_NAME", "Max")
HOST_LOOK = os.getenv("HOST_LOOK") or (
    "an original friendly cartoon man with a simple rounded design: big round head with warm peach skin, two "
    "large expressive dot eyes, bold expressive eyebrows, a small messy tuft of dark brown hair, a mustard-yellow "
    "hoodie, navy trousers and white trainers, slim rounded limbs, drawn in the same clean flat vector style"
)
CREW = {HOST_NAME: (HOST_LOOK, "every topic")}  # kept as a 'crew of one' so the rest of the code stays simple
LEAD = HOST_NAME
CAST = f"  - {HOST_NAME}: {HOST_LOOK}."
MASCOT = f"{HOST_NAME}, {HOST_LOOK}"

MASCOT_SHEET = ("Character model sheet of ONE character: {mascot}. Show the same character four times side by side: "
                "standing waving and smiling, thinking with hand on chin, shocked with wide "
                "eyes, and pointing excitedly. Plain soft cream background, no text. " + IMAGE_STYLE)

TRUSTED = ("peer-reviewed studies (journal pages, PubMed, DOI links), the NHS (nhs.uk), UK or international "
           "universities (.ac.uk, .edu), official science bodies (NIH, WHO, NICE, NASA, APA, Cochrane), and for money "
           "topics official sources (Bank of England, FCA, MoneyHelper, ONS, gov.uk, IFS, OECD, IMF, central banks)")

RESEARCH = """You find video topics for a YouTube channel.
{brief}

Give 8 ideas, ranked best first, and make them VARIED - at most 2 from any one format and never two on the
same subject. Cover at least 5 different formats from: unbelievable facts, what if, money mind, myths busted,
why do we..., trending explained, how to. At least 2 must be trending (something specific people are talking
about on X or in the news this week - name the post, person, clip or event and roughly when) and at least 2
must be questions lots of people genuinely search for (check with search). Spread across subjects: brain,
body, behaviour, money, space/nature/the world, history of human habits. Titles should make people NEED to click.
A good idea has: a concrete, specific hook (names, numbers, a real moment); a surprising answer backed by
peer-reviewed research; a practical takeaway. Reject vague or forced ideas.
NEVER suggest anything about politics, elections, political parties or politicians, government policy
debates, immigration, religion, wars or culture-war issues - even if it is trending. Also avoid: diagnosing
conditions, medication, self-harm or suicide, eating disorders, tragedies,
mocking private people, specific investment or crypto tips, get-rich-quick claims. {avoid}
Return ONLY JSON: {{"ideas": [{{"title": "...", "type": "format name", "hook": "the specific opening",
"why_now": "evidence people care: the trend or what people search", "angle": "the research answer in one line",
"interest": "high|medium|low"}}]}}"""

PACK = """You are the researcher for a YouTube explainer. Topic: {topic}

Search the web (and X for the trending moment). Build a FACT PACK the writer will use - the writer can only
state what is in this pack, so make it rich: 10-14 facts, mostly from {trusted}.
For each fact copy a short exact quote from the page that proves it, and give the exact page URL. Prefer
abstracts or official pages that are publicly readable. Note limits honestly (sample size, mice not humans,
correlation not causation). Also give the specific real-world hook (what exactly happened, who, when, numbers)
with its source (news is fine for the hook only).

Return ONLY JSON: {{"hook": {{"text": "...", "source": {{"title": "...", "url": "..."}}}},
 "facts": [{{"id": "F1", "fact": "plain-English fact", "quote": "exact words from the page", "limits": "...",
            "source": {{"title": "...", "url": "..."}}}}],
 "big_question": "the one question the video answers", "takeaway": "one practical thing to try"}}"""

WRITE = """You are a top YouTube scriptwriter (think the clarity of Kurzgesagt, the warmth of a great podcast
host, the dry wit of a British panel show). Money topics: general education only - never tell the viewer
what to buy, sell or invest in; mention once, lightly, that it isn't financial advice. Write a {minutes}-minute video: {words} words of narration in total
(count them - under {min_words} words is a failure).
{brief}

Use ONLY the facts in the FACT PACK below for anything factual. Every line that states a fact must list the
fact ids it uses in "facts". Lines with no fact (story, jokes, transitions, the takeaway) have "facts": [].
Never invent numbers, studies or details that aren't in the pack. Describe research honestly, including
its limits where they matter.

Structure:
1. Cold open (first 10-15 seconds): drop straight into the most gripping detail of the hook, then pose the big
   question so the viewer needs the answer.
2. The promise (next 15-25 seconds): welcome them in one warm line, then say clearly what this video is about
   and what they'll know by the end - name the 2-3 things they'll learn, in a way that teases rather than
   spoils ("by the end you'll know why..., what... and the one thing to do tonight").
3. Three or four acts that deliver those promises in order. Start each act by saying which part we're on in a
   natural way (no "chapter one"), give a concrete everyday example so it feels like the viewer's life, and
   end each act with a reason to keep watching.
4. Pay-off: answer the big question clearly.
5. Quick recap: the 2-3 key things in one or two short sentences, then the practical takeaway explained so
   someone could actually do it today.
6. A short warm sign-off: ask a question for the comments, and a subscribe ask that fits the joke of the video.
Channel moments (required, said naturally in the narrator's voice): in the promise section one line like
"Welcome to The Resilient Mind, where we..." (vary it); about halfway, one quick light-hearted line asking
them to subscribe if they're enjoying it; and the sign-off above.
Hook the viewer: the first sentence must be the most surprising, specific thing in the whole video.

Voice and style: talk to "you". Plain English a curious 12-year-old could follow: no jargon (if a technical
term is unavoidable, explain it in the same sentence with an everyday comparison). Short, natural spoken sentences that sound good read aloud. Vary rhythm.
Each sentence must follow logically from the one before - no non-sequiturs, no repeating the same point.
Humour: dry, clever British wit woven through (roughly every 30-40 seconds): wry asides, absurdly specific
comparisons, gently roasting how our brains behave, self-aware narrator moments. Jokes must arise naturally
from the topic, be clearly jokes, never distort a fact, and never mock mental illness, struggles, looks or
groups of people. Never write meta labels like "plot twist", "running gag", "open loop" or "fun fact".

Visuals: the on-screen star is a cartoon man who plays "you" (the viewer) acting out the story. NEVER
mention him or name him in the narration. Split the narration into scenes of 1-3 sentences ({scenes} or so).
For each scene choose:
- "visual": "image" with "image_prompt": one clear, specific picture that LITERALLY shows what this
  line is about - its main subject and action (a line about a goldfish's memory shows a goldfish in a bowl
  looking puzzled; a line about prices rising shows a shopper staring at a long receipt). Real setting with a
  full background. Describe only things and actions, never any writing, labels or numbers. Never a generic
  "person thinking" picture. ALSO give "image_prompts": a list with ONE picture per sentence of the
  narration (same rules), so the picture changes every few seconds and each sentence's key moment is shown -
  "image_prompt" is the first of them. If the
  host is in it set "mascot": true and give him a clear expression and action. Real scenes with objects
  otherwise. Never real people, brands, logos or recognisable characters.
- "visual": "diagram" ONLY when the line contains a number, a comparison, steps or brain regions taken from
  the pack, with "diagram" set to one of:
  {{"type": "stat", "value": "<number from the pack>", "label": "max 8 words"}}
  {{"type": "bars", "title": "...", "items": [{{"label": "max 3 words", "value": <number>, "display": "..."}}]}}
  {{"type": "steps", "title": "...", "items": ["max 6 words", "..."]}}
  {{"type": "compare", "left_title": "...", "left": "max 12 words", "right_title": "...", "right": "max 12 words"}}
  {{"type": "brain", "title": "...", "regions": [{{"name": "region name", "note": "max 5 words"}}]}}
  Use diagrams for roughly 1 scene in 5.
- "onscreen": for some image scenes, a punchy 2-5 word caption; otherwise "".
- "chapter": a short chapter title on the first scene of each act (first scene = "Intro"), otherwise "".
The host should appear in about half the image scenes, including the first and last scene.

Also write a stand-alone 40-55 second vertical Short (110-140 words, 5-8 scenes, same scene format) that opens
with the most surprising fact in the first sentence and lands one good joke.

Return ONLY JSON:
{{"titles": ["3 options, max 60 characters, specific and curiosity-driven, never misleading"],
 "thumbnail_text": "2-3 huge punchy words that create curiosity (not the title)", "thumbnail_prompt": "one bold, simple, funny image with the cartoon host reacting big",
 "description": "2-3 sentence summary", "tags": ["8-12 tags"],
 "scenes": [{{"narration": "...", "facts": ["F1"], "visual": "image", "image_prompt": "...",
             "image_prompts": ["one per sentence"], "diagram": null, "mascot": true, "onscreen": "", "chapter": "Intro"}}],
 "short": {{"title": "max 60 characters", "scenes": [ same format, without "chapter" ]}}}}

FACT PACK:
{pack}"""

WRITE_SHORT = """You are a top short-form video writer (think the best science Shorts and TikToks: instant hook,
fast, funny, satisfying). Write ONE vertical Short of 45-60 seconds: {words} words of narration (no fewer than
{min_words}).
{brief}

Use ONLY the facts in the FACT PACK below for anything factual; list the fact ids a scene uses in "facts".
Never invent numbers or details.

Rules:
- Line 1 (first 2 seconds) is the single most jaw-dropping, specific thing in the pack, in under 12 words.
  No greeting, no "did you know", no setup.
- Then build fast: each scene reveals something new and more surprising. Plain English, short punchy spoken
  sentences, talk to "you". At least two genuinely clever dry British jokes, never mocking people or groups.
- Final scene: the pay-off or one thing to try, then a quick "Follow The Resilient Mind for more" said in a
  fun way that fits the video, ideally looping back to the opening line so it rewatches naturally.
- Never mention or name the cartoon host. No meta labels like "plot twist" or "fun fact".
- Money topics: general education only, never what to buy, sell or invest in.

Scenes: 7-10 scenes, each 1-2 short sentences (about 5-7 seconds spoken). Every scene becomes a MOVING
animated clip, so for each give:
- "image_prompt": one vivid, specific, cinematic first frame in a real setting with a full background that
  acts out the line (the host in about half the scenes, including the first, with a big clear expression).
  Describe only things and actions, never writing, labels or numbers.
- "motion": what moves in the clip, in one sentence - the character's action plus a camera move
  (e.g. "he leaps back as the alarm explodes into confetti, camera pushes in fast").
- "mascot": true if the host is in it.
- "onscreen": a punchy 2-4 word caption for about half the scenes, else "".
- "visual": "image" (or "diagram" for at most one scene with a striking number from the pack, using
  {{"type": "stat", "value": "<number>", "label": "max 8 words"}}).

Return ONLY JSON:
{{"titles": ["3 options, max 60 characters, curiosity-driven, never misleading"],
 "description": "2 sentences, then a question for the comments", "tags": ["8-12 tags"],
 "scenes": [{{"narration": "...", "facts": ["F1"], "visual": "image", "image_prompt": "...", "motion": "...",
             "diagram": null, "mascot": true, "onscreen": ""}}]}}

FACT PACK:
{pack}"""

EXPAND = """This script is {have} words but must be at least {need} words. Expand it to about {target} words by
deepening the acts with more facts from the FACT PACK, richer everyday examples and a little more wit -
never padding or repetition. Keep everything good, keep the same JSON format and rules, keep fact ids.

FACT PACK:
{pack}

SCRIPT:
{script}"""

POLISH = """You are the editor. Read this whole script aloud in your head and improve it:
- every sentence must follow logically from the previous one; fix anything confusing or clunky
- replace jargon with plain everyday words (a curious 12-year-old must follow every line)
- make sure the "Welcome to The Resilient Mind" line, the mid-video subscribe nudge and the comment question +
  subscribe sign-off are all there; add them if missing
- every 2-3 lines needs either a surprising detail, a joke or a question - cut anything dull or academic
- make sure every image scene has "image_prompts" with one picture per sentence
- check every image_prompt literally shows the subject and action of its own line; rewrite any that are
  generic, abstract or about a different line
- cut repetition; sharpen jokes that fall flat, remove ones that don't fit; keep it warm and witty
- the narration must never mention or name the cartoon host
- keep every fact exactly as supported by the FACT PACK and keep the "facts" ids on each scene
- keep the length (at least {need} words) and the same JSON format, scenes, visuals and diagrams
Return ONLY the improved JSON.

FACT PACK:
{pack}

SCRIPT:
{script}"""

CLAIMSCAN = """For each numbered line, answer whether it states a factual claim about the world (a number,
study result, how the brain or body works, a historical fact). Jokes, opinions, advice and story don't count.
Return ONLY JSON: {{"claims": [line numbers that state a factual claim]}}

{lines}"""

REPAIR = """These scenes make claims, but their source links are dead, made up or not from {trusted}.
For each one, search and either (a) find a real trusted source that supports the claim and return its exact
URL, or (b) rewrite the narration so it no longer makes that claim (then sources: []).
Return ONLY JSON: {{"scenes": [{{"index": 0, "narration": "...", "sources": [{{"title": "...", "url": "https://..."}}]}}]}}

Scenes:
{scenes}"""

CLAIMCHECK = """You check one line of a YouTube script against the pages it cites. You can ONLY use the page text
below - no outside knowledge. Context (the lines around it): {context} Jokes, opinions and the subscribe line need no support; check every factual claim
(numbers, study results, how the brain works) and any diagram numbers.

Line: {narration}
Diagram (if any): {diagram}

Cited pages:
{pages}

Return ONLY JSON: {{"supported": "yes" | "partly" | "no",
 "quote": "the exact sentence copied word-for-word from a page above that supports the main claim ('' if none)",
 "problem": "what isn't supported ('' if fine)",
 "safer_wording": "if partly/no: rewrite the line in the same tone so it only says what the pages support and still flows with the context, else ''",
 "diagram_ok": true}}"""

