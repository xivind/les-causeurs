"""The arc: measures the salon after each message, and makes the remark that is due."""

from causeurs.engine.context import SalonContext
from causeurs.facts.enums import AgentKind, Problem, StreamKind
from causeurs.rules.arc import Heard, RemarkCheck, change, due_remark, measure, opening_over
from causeurs.store import salon as salon_store
from causeurs.store.agents import built_in
from causeurs.store.streams import entries_of_kind
from causeurs.texts.arc import MIDPOINT_REMARK, REMARKS


class Measuring:
    """Keeps one salon's state per message, and the Rapporteur's remarks on it."""

    def __init__(self, context: SalonContext) -> None:
        self._context = context

    def measure(self) -> int | None:
        """Store the state after each measured message that has none; the first new crossing."""
        salon = self._context.salon()
        mode_arc = self._context.preset(salon).arc
        arc = self._context.options.arc
        previous = salon_store.last_state(self._context.salon_id)
        measured = salon_store.measured_authors(self._context.salon_id)
        members = self._context.awake_members()
        crossed: int | None = None
        for index, (seq, _) in enumerate(measured):
            if previous is not None and seq <= previous.message_seq:
                continue
            upto = measured[: index + 1]
            window = [m for m, _ in upto[-arc.window :]]
            reports = salon_store.reports(self._context.salon_id, window)
            own = tuple(report for report in reports if report.message_seq == seq)
            spoken = {author for _, author in upto}
            silent = sum(1 for member in members if member.agent.id not in spoken)
            heard = Heard(seq, own, tuple(reports), opening_over(len(upto), silent, arc))
            state = measure(previous, heard, arc, mode_arc)
            self._context.recorder.add_state(state, change(previous, state))
            if crossed is None and any(
                episode.problem is Problem.OVER_CEILING and episode.held == 1
                for episode in state.episodes
            ):
                crossed = state.message_seq
            previous = state
        return crossed

    def take_stock(self) -> bool:
        """Measure the new messages, then make the remark that is due; True if one was made."""
        crossed = self.measure()
        state = salon_store.last_state(self._context.salon_id)
        if state is None:
            return False
        salon = self._context.salon()
        mode_arc = self._context.preset(salon).arc
        remarks = entries_of_kind(self._context.salon_id, StreamKind.REMARK)
        remarked = frozenset(
            (Problem(entry.data["problem"]), int(entry.data["episode_start"]))
            for entry in remarks
            if entry.data["problem"] is not None
        )
        since = None
        if remarks:
            last = int(remarks[-1].data["message_seq"])
            since = sum(
                1 for seq, _ in salon_store.measured_authors(self._context.salon_id) if seq > last
            )
        spent = salon_store.salon_tokens(self._context.salon_id)
        midpoint_due = 2 * spent >= salon.token_cap and not any(
            entry.data["problem"] is None for entry in remarks
        )
        remark = due_remark(
            RemarkCheck(state, crossed, remarked, since, midpoint_due),
            self._context.options.arc,
            mode_arc,
        )
        if remark is None:
            return False
        if remark.problem is None:
            text = MIDPOINT_REMARK
        else:
            variants = REMARKS[remark.problem]
            made = sum(1 for entry in remarks if entry.data["problem"] == remark.problem.value)
            text = variants[made % len(variants)]
        self._context.recorder.remark(built_in(AgentKind.RAPPORTEUR), remark, text, salon.beat)
        return True
