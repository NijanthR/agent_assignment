"""Human-in-the-loop approval for actions that change state."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from support_agent.messages import ToolCall

Decision = Literal["approve", "deny", "unclear"]

APPROVE_WORDS = (
    "yes",
    "yeah",
    "yep",
    "ok",
    "okay",
    "sure",
    "confirm",
    "approve",
    "approved",
    "go ahead",
    "proceed",
)
DENY_WORDS = (
    "no",
    "nope",
    "nah",
    "don't",
    "dont",
    "do not",
    "cancel",
    "stop",
    "decline",
    "deny",
    "reject",
    "never mind",
    "nevermind",
)


def _phrase_pattern(phrases: tuple[str, ...]) -> re.Pattern[str]:
    joined = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
    return re.compile(rf"(?<![a-z0-9])(?:{joined})(?![a-z0-9])")


_APPROVE_RE = _phrase_pattern(APPROVE_WORDS)
_DENY_RE = _phrase_pattern(DENY_WORDS)


def parse_decision(text: str) -> Decision:
    """Interpret the student's reply to an approval question."""
    lowered = text.lower().strip()
    if not lowered:
        return "unclear"
    if _DENY_RE.search(lowered):
        return "deny"
    if _APPROVE_RE.search(lowered):
        return "approve"
    return "unclear"


@dataclass
class PendingAction:
    call_id: str
    tool: str
    arguments: dict[str, Any]
    summary: str
    action_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @classmethod
    def from_call(cls, call: ToolCall, summary: str) -> PendingAction:
        return cls(
            call_id=call.id,
            tool=call.name,
            arguments=copy.deepcopy(call.arguments),
            summary=summary,
        )

    @property
    def fingerprint(self) -> str:
        canonical = json.dumps({"tool": self.tool, "arguments": self.arguments}, sort_keys=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_call(self) -> ToolCall:
        return ToolCall(self.call_id, self.tool, copy.deepcopy(self.arguments))


def describe_action(tool: str, arguments: dict[str, Any]) -> str:
    if tool == "create_ticket":
        category = arguments.get("category", "support")
        department = arguments.get("department", "the relevant office")
        article = "an" if str(category)[:1].lower() in "aeiou" else "a"
        summary = arguments.get("summary", "")
        return f'raise {article} {category} ticket for {department}: "{summary}"'
    if tool == "request_leave":
        return (
            f"submit a leave request from {arguments.get('from_date')} to "
            f"{arguments.get('to_date')} (reason: {arguments.get('reason', '')})"
        )
    if tool == "request_bonafide_certificate":
        return f"request a bonafide certificate for: {arguments.get('purpose', '')}"
    return f"run {tool} with {json.dumps(arguments)}"


def approval_question(action: PendingAction) -> str:
    return f"Before I continue: shall I {action.summary}? Please reply yes or no."


class ApprovalGate:
    """Enforces explicit, single-use approval for every state-changing call."""

    def needs_approval(self, call: ToolCall, requires_approval: bool) -> bool:
        return requires_approval

    def record_approval(self, action: PendingAction) -> None:
        """Kept for interface compatibility; approvals are single-use per action."""
        return None
