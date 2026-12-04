"""Exercise the current HA runtime without the older published pytest harness.

The full config-flow/entity/HTTP/WS suite runs on the harness's supported HA.
Here HTTP registration and Audarr network calls are mocked; HA's core, service
registry, WS registration/decorators/schemas and entity classes are real.
"""
import asyncio
import importlib
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import homeassistant  # Initialize the runtime's httpx alias first.
from homeassistant.core import HomeAssistant
from homeassistant import loader
from homeassistant.config_entries import ConfigEntryState
from custom_components import audarr
from custom_components.audarr.binary_sensor import AudarrBuddyConnected


async def main():
    for module in ('api','binary_sensor','buddy','button','calendar','config_flow',
                   'coordinator','entity','sensor','todo','update'):
        importlib.import_module(f'custom_components.audarr.{module}')
    with tempfile.TemporaryDirectory(prefix='audarr-ha-smoke-') as folder:
        hass = HomeAssistant(folder)
        loader.async_setup(hass)
        hass.http = SimpleNamespace(async_register_static_paths=AsyncMock(), register_view=Mock())
        try:
            assert await audarr.async_setup(hass, {})
            assert hass.services.has_service('audarr', 'get_summary')
            assert hass.http.register_view.call_count >= 4
            handlers = hass.data['websocket_api']
            for command in ('buddy_browse','buddy_copy_artists','buddy_copy_tracks',
                            'buddy_activity','buddy_copy_report','buddy_transfer_action'):
                assert 'audarr/'+command in handlers

            buddy={'id':7,'name':'Office','status':'active','online':True,'avatar_hash':''}
            entry=SimpleNamespace(entry_id='smoke', domain='audarr', title='Audarr',
                state=ConfigEntryState.LOADED, data={'url':'http://audarr.invalid'})
            coordinator=SimpleNamespace(config_entry=entry, last_update_success=True,
                data={'buddies':{'enabled':True,'connections':[buddy]}},
                async_request_refresh=AsyncMock(), async_add_listener=Mock())
            client=SimpleNamespace(request=AsyncMock(return_value={'id':88,'status':'queued'}))
            entry.runtime_data=SimpleNamespace(client=client, coordinator=coordinator)
            hass.config_entries=SimpleNamespace(async_entries=lambda domain:[entry],
                async_get_entry=lambda eid:entry if eid=='smoke' else None)
            entity=AudarrBuddyConnected(coordinator, buddy)
            assert entity.available and entity.is_on
            buddy.update(name='Music room',online=False)
            assert not entity.is_on and entity.name=='Music room connected'
            coordinator.data['buddies']['connections']=[]
            assert not entity.available

            connection=SimpleNamespace(user=SimpleNamespace(is_admin=True),
                send_result=Mock(),send_error=Mock())
            handler,schema=handlers['audarr/buddy_copy_tracks']
            message=schema({'id':1,'type':'audarr/buddy_copy_tracks','entry_id':'smoke',
                'buddy_id':7,'album_id':9,'track_ids':[3],
                'root_folder_id':1,'quality_profile_id':2,'metadata_profile_id':1})
            handler(hass,connection,message)
            await hass.async_block_till_done()
            connection.send_error.assert_not_called()
            assert connection.send_result.call_args.args==(1,{'id':88,'status':'queued'})
            assert client.request.call_args.args==('POST','/buddies/7/transfer')
            assert client.request.call_args.kwargs['json']['track_ids']==[3]
            client.request.reset_mock();connection.user.is_admin=False
            handler(hass,connection,message)
            await hass.async_block_till_done()
            assert connection.send_error.call_args.args[1]=='unauthorized'
            client.request.assert_not_called()
            print('Current HA: module imports, service/HTTP/WS registration, buddy '
                  'entity updates, exact copy selection and administrator enforcement passed.')
        finally:
            await hass.async_stop()


if __name__=='__main__':
    asyncio.run(main())
