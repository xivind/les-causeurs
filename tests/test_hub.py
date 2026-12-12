"""The in-process hub."""

from causeurs.hub import Hub, SalonUpdate, StatusUpdate, Toast


async def test_every_subscriber_gets_every_item_in_order() -> None:
    hub = Hub()
    first, second = hub.subscribe(), hub.subscribe()
    update = SalonUpdate(salon_id=1, seq=1, kind="message", payload={"text": "Hi"})
    status = StatusUpdate(salon_id=1, kind="hand", payload={"raised": True})
    toast = Toast(level="error", text="Sally Fisher skipped a turn: the model call failed.")

    hub.publish(update)
    hub.publish(status)
    hub.publish(toast)

    assert [first.get_nowait(), first.get_nowait(), first.get_nowait()] == [
        update,
        status,
        toast,
    ]
    assert [second.get_nowait(), second.get_nowait(), second.get_nowait()] == [
        update,
        status,
        toast,
    ]


async def test_an_unsubscribed_queue_gets_nothing_more() -> None:
    hub = Hub()
    queue = hub.subscribe()
    hub.unsubscribe(queue)

    hub.publish(Toast(level="success", text="Saved."))

    assert queue.empty()


def test_publishing_with_no_subscribers_is_fine() -> None:
    Hub().publish(Toast(level="warning", text="Nobody listens."))
