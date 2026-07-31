

import re

from app.config import settings


class AdaptiveThreshold:

    def __init__(self):
        self.default = settings.similarity_threshold

    # -----------------------------
    # Keyword groups
    # -----------------------------

    TIME_PATTERNS = [
        r"\btoday\b",
        r"\blatest\b",
        r"\brecent\b",
        r"\bcurrent\b",
        r"\bnews\b",
        r"\bweather\b",
        r"\bstock\b",
        r"\bprice\b",
        r"\blive\b",
    ]

    CREATIVE_PATTERNS = [
        r"\bwrite\b",
        r"\bstory\b",
        r"\bpoem\b",
        r"\bessay\b",
        r"\blyrics\b",
        r"\broleplay\b",
    ]

    CODE_PATTERNS = [
        r"\bpython\b",
        r"\bjava\b",
        r"\bc\+\+\b",
        r"\bjavascript\b",
        r"\berror\b",
        r"\bexception\b",
        r"\bbug\b",
        r"\bleetcode\b",
        r"\balgorithm\b",
    ]

    def _match(self, text: str, patterns: list[str]) -> bool:
        return any(re.search(pattern, text) for pattern in patterns)

    def threshold(self, prompt: str) -> float | None:
        """
        Returns similarity threshold.

        None means:
            Skip cache completely.
        """

        prompt = prompt.lower()



        if self._match(prompt, self.CREATIVE_PATTERNS):
            return None



        if self._match(prompt, self.TIME_PATTERNS):
            return 0.99


        if self._match(prompt, self.CODE_PATTERNS):
            return 0.90


        return self.default


    def learn_from_feedback(
        self,
        similarity: float,
        accepted: bool,
    ):
        """
        Placeholder for future online learning.

        Phase 4:
            Learn threshold from user feedback.
        """
        pass


adaptive_threshold = AdaptiveThreshold()
