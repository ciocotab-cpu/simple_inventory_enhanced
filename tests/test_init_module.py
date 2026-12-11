"""Tests for custom_components.simple_inventory_enhanced.__init__ (integration setup/unload)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.simple_inventory_enhanced import (
    async_remove_entry,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.simple_inventory_enhanced.const import (
    DOMAIN,
    SERVICE_ADD_ITEM,
    SERVICE_DECREMENT_ITEM,
    SERVICE_GET_ALL_ITEMS,
    SERVICE_GET_INVENTORY_CONSUMPTION_RATES,
    SERVICE_GET_ITEM_CONSUMPTION_RATES,
    SERVICE_GET_ITEMS,
    SERVICE_INCREMENT_ITEM,
    SERVICE_LOOKUP_BARCODE_PRODUCT,
    SERVICE_LOOKUP_BY_BARCODE,
    SERVICE_REMOVE_ITEM,
    SERVICE_SCAN_BARCODE,
    SERVICE_UPDATE_ITEM,
)


@pytest.fixture
def hass_mock() -> MagicMock:
    hass = MagicMock()
    hass.data = {}

    hass.services = MagicMock()
    hass.services.async_register = MagicMock()
    hass.services.async_remove = MagicMock()
    hass.services.async_call = AsyncMock()
    hass.services.has_service = MagicMock(return_value=True)

    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()

    hass.config_entries = MagicMock()
    hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    hass.config_entries.async_entries = MagicMock(return_value=[])

    hass.config_entries.flow = MagicMock()
    hass.config_entries.flow.async_init = AsyncMock()

    # default; individual tests override when needed
    hass.async_create_task = MagicMock(side_effect=lambda coro: asyncio.create_task(coro))
    return hass


@pytest.fixture
def entry1() -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "inv_1"
    entry.title = "Kitchen"
    entry.data = {"name": "Kitchen", "entry_type": "inventory", "create_global": False}
    return entry


@pytest.fixture
def entry2() -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "inv_2"
    entry.title = "Pantry"
    entry.data = {"name": "Pantry", "entry_type": "inventory", "create_global": False}
    return entry


@pytest.mark.asyncio
async def test_async_setup_entry_first_creates_repo_and_registers_services(
    hass_mock: MagicMock, entry1: MagicMock
) -> None:
    hass_mock.async_create_task = MagicMock(side_effect=lambda coro: asyncio.create_task(coro))

    with (
        patch("custom_components.simple_inventory_enhanced.InventoryRepository") as repo_cls,
        patch(
            "custom_components.simple_inventory_enhanced.SimpleInventoryCoordinator"
        ) as coord_cls,
        patch("custom_components.simple_inventory_enhanced.TodoManager") as todo_cls,
        patch("custom_components.simple_inventory_enhanced.ServiceHandler") as handler_cls,
        patch(
            "custom_components.simple_inventory_enhanced.add_extra_js_url"
        ) as add_extra_js_url_mock,
        patch(
            "custom_components.simple_inventory_enhanced.async_register_intents"
        ) as register_intents_mock,
    ):
        repo = repo_cls.return_value
        repo.async_initialize = AsyncMock()
        repo.async_close = AsyncMock()

        coord = coord_cls.return_value
        coord.async_initialize = AsyncMock()
        coord.async_unload = AsyncMock()
        coord.async_upsert_inventory_metadata = AsyncMock()

        todo_cls.return_value = MagicMock()

        handler = handler_cls.return_value
        handler.async_update_item = AsyncMock()
        handler.async_add_item = AsyncMock()
        handler.async_remove_item = AsyncMock()
        handler.async_increment_item = AsyncMock()
        handler.async_decrement_item = AsyncMock()
        handler.async_get_items = AsyncMock()
        handler.async_get_items_from_all_inventories = AsyncMock()

        ok = await async_setup_entry(hass_mock, entry1)
        assert ok is True

        # Repo created and scheduled
        repo_cls.assert_called_once_with(hass_mock)
        repo.async_initialize.assert_called_once()
        hass_mock.async_create_task.assert_called_once()

        # repository_task should be cleared after awaiting
        assert hass_mock.data[DOMAIN]["repository_task"] is None

        # Coordinator created and initialized
        coord_cls.assert_called_once()
        coord.async_initialize.assert_awaited_once()
        coord.async_upsert_inventory_metadata.assert_awaited_once()

        hass_mock.http.async_register_static_paths.assert_awaited_once()
        static_path = hass_mock.http.async_register_static_paths.call_args.args[0][0]
        assert static_path.url_path == f"/{DOMAIN}"
        assert Path(static_path.path).parent.name == "simple_inventory_enhanced"
        assert Path(static_path.path).name == "www"
        assert static_path.cache_headers is False
        add_extra_js_url_mock.assert_called_once_with(
            hass_mock, f"/{DOMAIN}/simple-inventory-enhanced-card.js"
        )

        # Services registered once
        registered_names = {c.args[1] for c in hass_mock.services.async_register.call_args_list}
        assert registered_names == {
            SERVICE_UPDATE_ITEM,
            SERVICE_ADD_ITEM,
            SERVICE_REMOVE_ITEM,
            SERVICE_INCREMENT_ITEM,
            SERVICE_DECREMENT_ITEM,
            SERVICE_GET_ITEMS,
            SERVICE_GET_ALL_ITEMS,
            SERVICE_GET_INVENTORY_CONSUMPTION_RATES,
            SERVICE_GET_ITEM_CONSUMPTION_RATES,
            SERVICE_LOOKUP_BARCODE_PRODUCT,
            SERVICE_LOOKUP_BY_BARCODE,
            SERVICE_SCAN_BARCODE,
        }

        # Intents registered
        register_intents_mock.assert_called_once_with(hass_mock)

        # Domain data contains coordinator
        assert DOMAIN in hass_mock.data
        assert entry1.entry_id in hass_mock.data[DOMAIN]["coordinators"]


@pytest.mark.asyncio
async def test_async_setup_entry_second_does_not_reregister_services(
    hass_mock: MagicMock, entry1: MagicMock, entry2: MagicMock
) -> None:
    hass_mock.async_create_task = MagicMock(side_effect=lambda coro: asyncio.create_task(coro))

    with (
        patch("custom_components.simple_inventory_enhanced.InventoryRepository") as repo_cls,
        patch(
            "custom_components.simple_inventory_enhanced.SimpleInventoryCoordinator"
        ) as coord_cls,
        patch("custom_components.simple_inventory_enhanced.TodoManager"),
        patch("custom_components.simple_inventory_enhanced.ServiceHandler") as handler_cls,
        patch(
            "custom_components.simple_inventory_enhanced.add_extra_js_url"
        ) as add_extra_js_url_mock,
    ):
        repo = repo_cls.return_value
        repo.async_initialize = AsyncMock()

        coord = coord_cls.return_value
        coord.async_initialize = AsyncMock()
        coord.async_upsert_inventory_metadata = AsyncMock()

        handler = handler_cls.return_value
        handler.async_update_item = AsyncMock()
        handler.async_add_item = AsyncMock()
        handler.async_remove_item = AsyncMock()
        handler.async_increment_item = AsyncMock()
        handler.async_decrement_item = AsyncMock()
        handler.async_get_items = AsyncMock()
        handler.async_get_items_from_all_inventories = AsyncMock()

        await async_setup_entry(hass_mock, entry1)
        calls_after_first = hass_mock.services.async_register.call_count

        await async_setup_entry(hass_mock, entry2)
        calls_after_second = hass_mock.services.async_register.call_count

        assert calls_after_second == calls_after_first
        hass_mock.http.async_register_static_paths.assert_awaited_once()
        add_extra_js_url_mock.assert_called_once()


@pytest.mark.asyncio
async def test_card_static_path_is_reused_after_last_entry_unloads(
    hass_mock: MagicMock, entry1: MagicMock
) -> None:
    hass_mock.async_create_task = MagicMock(side_effect=lambda coro: asyncio.create_task(coro))

    with (
        patch("custom_components.simple_inventory_enhanced.InventoryRepository") as repo_cls,
        patch(
            "custom_components.simple_inventory_enhanced.SimpleInventoryCoordinator"
        ) as coord_cls,
        patch("custom_components.simple_inventory_enhanced.TodoManager"),
        patch("custom_components.simple_inventory_enhanced.ServiceHandler"),
        patch("custom_components.simple_inventory_enhanced.add_extra_js_url") as add_url,
        patch("custom_components.simple_inventory_enhanced.remove_extra_js_url") as remove_url,
        patch("custom_components.simple_inventory_enhanced.async_register_intents"),
        patch("custom_components.simple_inventory_enhanced.async_unregister_intents"),
    ):
        repo_cls.return_value.async_initialize = AsyncMock()
        repo_cls.return_value.async_close = AsyncMock()
        coord_cls.return_value.async_initialize = AsyncMock()
        coord_cls.return_value.async_unload = AsyncMock()
        coord_cls.return_value.async_upsert_inventory_metadata = AsyncMock()

        await async_setup_entry(hass_mock, entry1)
        await async_unload_entry(hass_mock, entry1)
        await async_setup_entry(hass_mock, entry1)

        hass_mock.http.async_register_static_paths.assert_awaited_once()
        assert add_url.call_count == 2
        remove_url.assert_called_once_with(
            hass_mock, f"/{DOMAIN}/simple-inventory-enhanced-card.js"
        )


@pytest.mark.asyncio
async def test_async_setup_entry_create_global_triggers_flow(
    hass_mock: MagicMock, entry1: MagicMock
) -> None:
    entry1.data["create_global"] = True
    hass_mock.async_create_task = MagicMock(side_effect=lambda coro: asyncio.create_task(coro))

    hass_mock.config_entries.async_entries = MagicMock(return_value=[])

    with (
        patch("custom_components.simple_inventory_enhanced.InventoryRepository") as repo_cls,
        patch(
            "custom_components.simple_inventory_enhanced.SimpleInventoryCoordinator"
        ) as coord_cls,
        patch("custom_components.simple_inventory_enhanced.TodoManager"),
        patch("custom_components.simple_inventory_enhanced.ServiceHandler"),
        patch("custom_components.simple_inventory_enhanced.add_extra_js_url"),
    ):
        repo_cls.return_value.async_initialize = AsyncMock()
        coord_cls.return_value.async_initialize = AsyncMock()
        coord_cls.return_value.async_upsert_inventory_metadata = AsyncMock()

        await async_setup_entry(hass_mock, entry1)

        hass_mock.config_entries.flow.async_init.assert_awaited_once()
        _, kwargs = hass_mock.config_entries.flow.async_init.call_args
        assert kwargs["data"]["entry_type"] == "global"


@pytest.mark.asyncio
async def test_async_unload_entry_non_last_keeps_services_and_repo(
    hass_mock: MagicMock, entry1: MagicMock, entry2: MagicMock
) -> None:
    coord1 = MagicMock()
    coord1.async_unload = AsyncMock()
    coord2 = MagicMock()
    coord2.async_unload = AsyncMock()
    repo = MagicMock()
    repo.async_close = AsyncMock()

    hass_mock.data[DOMAIN] = {
        "coordinators": {entry1.entry_id: coord1, entry2.entry_id: coord2},
        "services_registered": True,
        "repository": repo,
        "card_registered": True,
    }

    with patch(
        "custom_components.simple_inventory_enhanced.async_unregister_intents"
    ) as unregister_intents_mock:
        ok = await async_unload_entry(hass_mock, entry1)
        assert ok is True

        hass_mock.services.async_remove.assert_not_called()
        repo.async_close.assert_not_awaited()
        assert entry2.entry_id in hass_mock.data[DOMAIN]["coordinators"]
        unregister_intents_mock.assert_not_called()


@pytest.mark.asyncio
async def test_async_unload_entry_last_removes_services_and_closes_repo(
    hass_mock: MagicMock, entry1: MagicMock
) -> None:
    coord = MagicMock()
    coord.async_unload = AsyncMock()
    repo = MagicMock()
    repo.async_close = AsyncMock()

    hass_mock.data[DOMAIN] = {
        "coordinators": {entry1.entry_id: coord},
        "services_registered": True,
        "repository": repo,
        "card_registered": True,
    }

    with (
        patch(
            "custom_components.simple_inventory_enhanced.async_unregister_intents"
        ) as unregister_intents_mock,
        patch(
            "custom_components.simple_inventory_enhanced.remove_extra_js_url"
        ) as remove_extra_js_url_mock,
    ):
        ok = await async_unload_entry(hass_mock, entry1)
        assert ok is True

        removed_names = {c.args[1] for c in hass_mock.services.async_remove.call_args_list}
        assert removed_names == {
            SERVICE_ADD_ITEM,
            SERVICE_DECREMENT_ITEM,
            SERVICE_INCREMENT_ITEM,
            SERVICE_REMOVE_ITEM,
            SERVICE_UPDATE_ITEM,
            SERVICE_GET_ITEMS,
            SERVICE_GET_ALL_ITEMS,
            SERVICE_GET_INVENTORY_CONSUMPTION_RATES,
            SERVICE_GET_ITEM_CONSUMPTION_RATES,
            SERVICE_LOOKUP_BARCODE_PRODUCT,
            SERVICE_LOOKUP_BY_BARCODE,
            SERVICE_SCAN_BARCODE,
        }

        repo.async_close.assert_awaited_once()
        assert DOMAIN not in hass_mock.data
        unregister_intents_mock.assert_called_once_with(hass_mock)
        remove_extra_js_url_mock.assert_called_once_with(
            hass_mock, f"/{DOMAIN}/simple-inventory-enhanced-card.js"
        )


@pytest.mark.asyncio
async def test_async_remove_entry_deletes_inventory_and_closes_repo(
    entry1: MagicMock,
) -> None:
    """async_remove_entry must delete the inventory row and close the repo."""
    hass = MagicMock()
    mock_repo = MagicMock()
    mock_repo.async_initialize = AsyncMock()
    mock_repo.delete_inventory = AsyncMock(return_value=True)
    mock_repo.async_close = AsyncMock()

    with patch(
        "custom_components.simple_inventory_enhanced.InventoryRepository", return_value=mock_repo
    ):
        await async_remove_entry(hass, entry1)

    mock_repo.async_initialize.assert_awaited_once()
    mock_repo.delete_inventory.assert_awaited_once_with(entry1.entry_id)
    mock_repo.async_close.assert_awaited_once()


@pytest.mark.asyncio
async def test_async_remove_entry_closes_repo_even_on_error(
    entry1: MagicMock,
) -> None:
    """async_remove_entry must close the repo even if delete_inventory raises."""
    hass = MagicMock()
    mock_repo = MagicMock()
    mock_repo.async_initialize = AsyncMock()
    mock_repo.delete_inventory = AsyncMock(side_effect=RuntimeError("db error"))
    mock_repo.async_close = AsyncMock()

    with (
        patch(
            "custom_components.simple_inventory_enhanced.InventoryRepository",
            return_value=mock_repo,
        ),
        pytest.raises(RuntimeError, match="db error"),
    ):
        await async_remove_entry(hass, entry1)

    mock_repo.async_close.assert_awaited_once()
