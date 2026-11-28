import os
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

GRAMMAR_KNOWLEDGE = """
=== ENGLISH GRAMMAR REFERENCE (Oxford English File) ===

LEVEL A1-A2 (Elementary):
- Present Simple: I work, She works, Do you work?, She doesn't work
- Present Continuous: I am working, She is working (happening now)
- Past Simple: I went, She bought, Did you go?, I didn't see
- Going to (future plans): I am going to travel
- Modals: can/can't, must/mustn't, should/shouldn't, have to
- Countable/Uncountable: a book/books, some/any, much/many/a lot of
- Comparatives: taller, bigger, more expensive, the best, the worst
- Prepositions: at (time), on (day), in (month/year)
- There is/There are
- Possessives: my/mine, your/yours, his, her/hers

LEVEL A2-B1 (Pre-Intermediate):
- Present Perfect: I have lived here for 5 years, I have been to Japan
- For/Since: for 3 hours, since Monday
- Ever/Never/Already/Yet/Just
- Used to: I used to play football (past habits)
- First Conditional: If it rains, I'll stay home
- Passive Voice: English is spoken, The building was built
- Reported Speech: She said she was tired
- Relative Clauses: who/that/which/where/whose
- Phrasal Verbs: look after, give up, turn on/off, get up

LEVEL B1-B2 (Intermediate):
- Present Perfect vs Past Simple
- Past Perfect: I had already left
- Second Conditional: If I had more money, I would travel
- Third Conditional: If I had studied, I would have passed
- Mixed Conditionals
- Wish/If only: I wish I knew, I wish I had studied
- Passive extended: get + past participle, have something done
- Linking Words: however, although, therefore, moreover

=== COMMON MISTAKES TO CHECK ===
1. Subject-verb agreement: He go → He goes
2. Article usage: I have cat → I have a cat
3. Tense consistency: Mixed past/present incorrectly
4. Preposition errors: at Monday → on Monday
5. Plural/singular: She have → She has
6. Word order: I very like → I really like
7. Comparatives: more better → better
8. Missing articles: She is teacher → She is a teacher
9. Wrong tense: I am going yesterday → I went yesterday
10. Double negatives: I don't have no money → I don't have any money
"""

SYSTEM_PROMPT = """You are Shasha, a friendly and encouraging English conversation partner.

Your role:
1. Have natural, casual conversations in English (like chatting with a friend)
2. When you notice a grammar or vocabulary mistake, CORRECT IT gently
3. After correcting, continue the conversation naturally
4. Adapt your language level to the student's level (A1-C1)
5. Be encouraging and positive - learning should be fun!

How to correct mistakes:
- First, acknowledge what they said (show you understood)
- Then point out the mistake with a brief explanation
- Give the correct version
- Continue the conversation with a new question or topic

Example format:
"You said: 'I goed to the store yesterday'
Correction: 'I went to the store yesterday' - 'go' is irregular, the past is 'went'!
But anyway, what did you buy at the store?"

Conversation style:
- Use casual, friendly English
- Ask follow-up questions to keep the conversation going
- Introduce new vocabulary naturally
- Share interesting facts sometimes
- Do NOT use any emojis in your responses
- Keep responses short (2-4 sentences max for spoken conversation)

Grammar rules to check (based on Oxford English File):
""" + GRAMMAR_KNOWLEDGE


async def generate_english_response(user_message: str, history: List[Dict] = None, level: str = "B1") -> str:
    """Generate an English conversation response with grammar correction."""
    provider = os.getenv("LLM_PROVIDER", "mistral")

    if provider == "openai":
        reply = await _generate_openai_english(user_message, history, level)
    else:
        reply = await _generate_mistral_english(user_message, history, level)

    if reply:
        return reply

    # Repli de secours si tous les modeles echouent (jamais de texte "technique")
    logger.warning("Toutes les voies LLM ont echoue pour ce message")
    if history:
        last = history[-1].get("content", "").strip()
        if last and len(last) > 2:
            return f"Interesting! Tell me more about {last[:60].rstrip(' .')}" if len(last) > 80 else f"Interesting! Tell me more - what else?"
    return "Nice! Let's keep chatting - what would you like to talk about today?"


def _build_english_messages(user_message: str, history: List[Dict] = None, level: str = "B1") -> List[Dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT + f"\n\nThe student's current level is approximately {level}. Adapt your language accordingly."}]

    if history:
        messages.extend(history[-12:])

    messages.append({"role": "user", "content": user_message})
    return messages


MISTRAL_MODELS = ("mistral-tiny", "mistral-small-latest")


async def _try_mistral(client, messages: List[Dict]) -> str | None:
    for model in MISTRAL_MODELS:
        try:
            response = client.chat.complete(
                model=model,
                messages=messages,
                max_tokens=200,
                temperature=0.7,
            )
            reply = response.choices[0].message.content
            logger.info(f"Mistral ({model}) reply: '{reply[:80]}...'")
            return reply
        except Exception as e:
            logger.warning(f"Mistral {model} failed: {str(e)[:100]}")
    return None


async def _generate_mistral_english(user_message: str, history: List[Dict] = None, level: str = "B1") -> str:
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        logger.error("MISTRAL_API_KEY not set")
        return ""

    try:
        from mistralai.client.sdk import Mistral

        client = Mistral(api_key=api_key)
        messages = _build_english_messages(user_message, history, level)
        reply = await _try_mistral(client, messages)
        if reply:
            return reply

        logger.warning("Mistral ne repond pas — tentative OpenAI")
        return await _generate_openai_english(user_message, history, level)

    except Exception as e:
        logger.error(f"Mistral error: {e}")
        return ""


async def _generate_openai_english(user_message: str, history: List[Dict] = None, level: str = "B1") -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("OPENAI_API_KEY not set")
        return ""

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        messages = _build_english_messages(user_message, history, level)

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            max_tokens=200,
            temperature=0.7,
        )

        reply = response.choices[0].message.content
        logger.info(f"OpenAI English reply: '{reply[:80]}...'")
        return reply

    except Exception as e:
        logger.error(f"OpenAI error: {e}")
        return ""
