"""All the instructions the AI follows. Edit these to change the channel's style."""
import os

CHANNEL_BRIEF = os.getenv("CHANNEL_BRIEF") or (
    "Channel: The Resilient Mind. Niche: the brain, learning, how-to guides and motivation. Main format: fast, "
    "punchy explainers that take a moment trending on X right now and explain the brain or psychology behind it "
    "(why everyone is obsessed with X, why that viral clip makes us feel Y, how to actually learn Z faster). "
    "Audience: UK first, understandable anywhere in the English-speaking world. Tone: curious, warm, plain English, "
    "quick pace, one genuine 'wait, really?' moment every minute. Every video takes a clear point of view and ends "
    "with one practical thing the viewer can try today. Educational, never medical advice."
)

IMAGE_STYLE = os.getenv("IMAGE_STYLE") or (
    "simple hand-drawn cartoon in clean black ink line art on a plain white background, confident wobbly pen "
    "strokes, minimal detail, no shading, lots of white space, with ONE accent colour (warm yellow) used only to "
    "highlight the key object, like an editorial cartoon. No text, no letters, no logos, no watermarks"
)

# One consistent host. Change his look with /set HOST_LOOK <new description>
HOST_NAME = os.getenv("HOST_NAME", "Stickman")
HOST_LOOK = os.getenv("HOST_LOOK") or (
    "an original hand-drawn stick-figure man: perfectly round head, two small dot eyes, very expressive eyebrows, "
    "a simple line mouth, three short messy hair strands sticking up on top, thin straight black line body, arms "
    "and legs, small oval hands and feet, always drawn in the same clean black ink line style"
)
CREW = {HOST_NAME: (HOST_LOOK, "every topic")}  # kept as a 'crew of one' so the rest of the code stays simple
LEAD = HOST_NAME
CAST = f"  - {HOST_NAME}: {HOST_LOOK}."
MASCOT = f"{HOST_NAME}, {HOST_LOOK}"

MASCOT_SHEET = ("Character model sheet of ONE character: {mascot}. Show the same character four times side by side: "
                "standing waving and smiling, thinking with hand on chin and a question mark, shocked with wide "
                "eyes, and pointing excitedly. Plain white background. " + IMAGE_STYLE)

TRUSTED = ("peer-reviewed studies (journal pages, PubMed, DOI links), the NHS (nhs.uk), UK or international "
           "universities (.ac.uk, .edu), or official health/science bodies (NIH, WHO, NICE, gov.uk, APA, Cochrane)")

RESEARCH = """You find video topics for a YouTube channel.
{brief}

Give 8 ideas, ranked best first:
- 4 EVERGREEN: questions lots of people genuinely type into YouTube/Google about the brain, learning, habits,
  memory, focus or motivation (check with search that people really ask it and that strong research answers it).
- 4 TRENDING: something specific people are talking about on X or in the news this week (name the actual
  post, person, clip or study and roughly when), where real research explains the brain/psychology behind it.
A good idea has: a concrete, specific hook (names, numbers, a real moment); a surprising answer backed by
peer-reviewed research; a practical takeaway. Reject vague or forced ideas.
Avoid: diagnosing conditions, medication, self-harm or suicide, eating disorders, politics, tragedies,
mocking private people. {avoid}
Return ONLY JSON: {{"ideas": [{{"title": "...", "type": "evergreen|trending", "hook": "the specific opening",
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
host, the dry wit of a British panel show). Write a {minutes}-minute video: {words} words of narration in total
(count them - under {min_words} words is a failure).
{brief}

Use ONLY the facts in the FACT PACK below for anything factual. Every line that states a fact must list the
fact ids it uses in "facts". Lines with no fact (story, jokes, transitions, the takeaway) have "facts": [].
Never invent numbers, studies or details that aren't in the pack. Describe research honestly, including
its limits where they matter.

Structure:
1. Cold open (first 15 seconds): drop straight into the specific hook with real details, then pose the big
   question in a way that makes the viewer need the answer.
2. Three or four acts, each one revealing something more surprising than the last, each ending with a
   reason to keep watching. Use a concrete everyday example in every act so it feels like the viewer's life.
3. Pay-off: answer the big question clearly.
4. The practical takeaway, explained so someone could actually do it today.
5. A short warm sign-off with a subscribe ask that fits the joke of the video.

Voice and style: talk to "you". Short, natural spoken sentences that sound good read aloud. Vary rhythm.
Each sentence must follow logically from the one before - no non-sequiturs, no repeating the same point.
Humour: dry, clever British wit woven through (roughly every 30-40 seconds): wry asides, absurdly specific
comparisons, gently roasting how our brains behave, self-aware narrator moments. Jokes must arise naturally
from the topic, be clearly jokes, never distort a fact, and never mock mental illness, struggles, looks or
groups of people. Never write meta labels like "plot twist", "running gag", "open loop" or "fun fact".

Visuals: the on-screen star is a stick-figure man who plays "you" (the viewer) acting out the story. NEVER
mention him or name him in the narration. Split the narration into scenes of 1-3 sentences ({scenes} or so).
For each scene choose:
- "visual": "image" with "image_prompt": one clear, specific, funny picture that acts out the line. If the
  stick man is in it set "mascot": true and give him a clear expression and action. Simple objects/symbols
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
The stick man should appear in about half the image scenes, including the first and last scene.

Also write a stand-alone 40-55 second vertical Short (110-140 words, 5-8 scenes, same scene format) that opens
with the most surprising fact in the first sentence and lands one good joke.

Return ONLY JSON:
{{"titles": ["3 options, max 60 characters, specific and curiosity-driven, never misleading"],
 "thumbnail_text": "2-4 punchy words", "thumbnail_prompt": "one bold, simple, funny image with the stick man reacting big",
 "description": "2-3 sentence summary", "tags": ["8-12 tags"],
 "scenes": [{{"narration": "...", "facts": ["F1"], "visual": "image", "image_prompt": "...", "diagram": null,
             "mascot": true, "onscreen": "", "chapter": "Intro"}}],
 "short": {{"title": "max 60 characters", "scenes": [ same format, without "chapter" ]}}}}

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
- cut repetition; sharpen jokes that fall flat, remove ones that don't fit; keep it warm and witty
- the narration must never mention or name the stick man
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

