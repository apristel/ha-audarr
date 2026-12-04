"""Buddy entities, metadata isolation, and explicit copy requests through HA."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from homeassistant.helpers import entity_registry as er
from custom_components.audarr.buddy import browse, _perform
from .test_integration import setup, SUMMARY


async def test_buddy_sensor_appears_updates_name_and_goes_unavailable_when_removed(hass,aioclient_mock):
    entry=await setup(hass,aioclient_mock);c=entry.runtime_data.coordinator
    data=deepcopy(SUMMARY);data['buddies']={'enabled':True,'connections':[{'id':7,'name':'Office','status':'active','online':True,'avatar_hash':'','last_seen':1}]}
    c.async_set_updated_data(data);await hass.async_block_till_done()
    entity=er.async_get(hass).async_get_entity_id('binary_sensor','audarr',entry.entry_id+'_buddy_7_connected')
    assert entity and hass.states.get(entity).state=='on'
    changed=deepcopy(data);changed['buddies']['connections'][0].update(name='Music room',online=False)
    c.async_set_updated_data(changed);await hass.async_block_till_done()
    assert hass.states.get(entity).state=='off'
    assert 'Music room' in hass.states.get(entity).name
    changed['buddies']['connections']=[];c.async_set_updated_data(changed);await hass.async_block_till_done()
    assert hass.states.get(entity).state=='unavailable'


async def test_buddy_metadata_does_not_forward_disk_paths_or_keys():
    client=SimpleNamespace(request=AsyncMock(return_value={'artist':{'id':1,'name':'Artist','path':'secret'},'albums':[{'id':2,'title':'Album','path':'secret'}],'relay_token':'private'}))
    data=await browse(client,'artist',1,item_id=1)
    assert data['name']=='Artist' and data['albums'][0]['title']=='Album'
    assert 'secret' not in str(data) and 'relay_token' not in data
    client.request.return_value={'id':2,'title':'Album','artist':{'id':1,'name':'Artist','private_key':'private'},'tracks':[{'id':3,'title':'Song','available':True,'owned':False,'file_path':'secret'}]}
    data=await browse(client,'album',1,item_id=2)
    assert data['artist_name']=='Artist' and data['tracks'][0]['id']==3
    assert 'secret' not in str(data) and 'private' not in str(data)


async def test_non_admin_cannot_start_or_cancel_buddy_transfers():
    connection=SimpleNamespace(user=SimpleNamespace(is_admin=False),send_error=Mock(),send_result=Mock())
    await _perform(None,connection,{'id':9},'POST','/buddies/copy-artists',{'artists':[]},write=True)
    assert connection.send_error.call_args.args[1]=='unauthorized'
    connection.send_result.assert_not_called()


async def test_buddy_copy_commands_relay_exact_reviewed_selection(hass,aioclient_mock,hass_ws_client):
    entry=await setup(hass,aioclient_mock)
    request=AsyncMock(return_value={'id':88,'status':'queued','report_id':'a'*32})
    entry.runtime_data.client.request=request
    entry.runtime_data.coordinator.async_request_refresh=AsyncMock()
    ws=await hass_ws_client(hass)
    body={'type':'audarr/buddy_copy_artists','id':1,'entry_id':entry.entry_id,'artists':[{'buddy_id':2,'artist_id':5}],
          'root_folder_id':3,'quality_profile_id':4,'metadata_profile_id':1}
    await ws.send_json(body);result=await ws.receive_json()
    assert result['success'] and result['result']['id']==88
    assert request.call_args.args==('POST','/buddies/copy-artists')
    assert request.call_args.kwargs['json']['artists']==[{'buddy_id':2,'artist_id':5}]
    body={'type':'audarr/buddy_copy_tracks','id':2,'entry_id':entry.entry_id,'buddy_id':2,'album_id':9,'track_ids':[7,8],
          'root_folder_id':3,'quality_profile_id':4,'metadata_profile_id':1}
    await ws.send_json(body);result=await ws.receive_json();assert result['success']
    assert request.call_args.args==('POST','/buddies/2/transfer')
    assert request.call_args.kwargs['json']['track_ids']==[7,8]
    request.reset_mock();body.update(id=3,track_ids=[])
    await ws.send_json(body);result=await ws.receive_json();assert not result['success'];request.assert_not_called()


async def test_buddy_browser_and_activity_are_read_only(hass,aioclient_mock,hass_ws_client):
    entry=await setup(hass,aioclient_mock)
    request=AsyncMock(return_value={'records':[{'id':5,'name':'Artist','path':'secret'}],'total':1})
    entry.runtime_data.client.request=request
    ws=await hass_ws_client(hass)
    await ws.send_json({'id':1,'type':'audarr/buddy_browse','entry_id':entry.entry_id,'view':'catalog','buddy_id':2})
    result=await ws.receive_json();assert result['success'];assert 'secret' not in str(result)
    assert request.call_args.args[0]=='GET'
    request.return_value={'transfers':[{'id':7,'title':'Copy','status':'downloading','done':25,'total':100,'settings':{'private_key':'never'}}]}
    await ws.send_json({'id':2,'type':'audarr/buddy_activity','entry_id':entry.entry_id})
    result=await ws.receive_json();assert result['success'] and result['result']['transfers'][0]['done']==25
    assert 'private_key' not in str(result)


async def test_buddy_avatar_is_proxied_through_ha_and_bad_content_is_rejected(hass,aioclient_mock,hass_client):
    entry=await setup(hass,aioclient_mock);client=await hass_client()
    original=entry.runtime_data.client.request
    async def route(method,path,**kwargs):
        if path.endswith('/avatar'): return request.return_value
        return await original(method,path,**kwargs)
    request=AsyncMock(side_effect=route,return_value=(b'\xff\xd8avatar','image/jpeg'))
    entry.runtime_data.client.request=request
    result=await client.get(f'/api/audarr/{entry.entry_id}/buddy/7/avatar')
    assert result.status==200 and await result.read()==b'\xff\xd8avatar'
    assert request.call_args.args==('GET','/buddies/7/avatar')
    request.return_value=(b'<svg>bad</svg>','image/svg+xml')
    result=await client.get(f'/api/audarr/{entry.entry_id}/buddy/7/avatar');assert result.status==404
    data=deepcopy(SUMMARY);data['buddies']={'enabled':True,'connections':[{'id':7,'name':'Office','status':'active','online':True,'avatar_hash':'a'*64}]}
    entry.runtime_data.coordinator.async_set_updated_data(data);await hass.async_block_till_done()
    entity=er.async_get(hass).async_get_entity_id('binary_sensor','audarr',entry.entry_id+'_buddy_7_connected')
    picture=hass.states.get(entity).attributes['entity_picture']
    assert f'/api/audarr/{entry.entry_id}/buddy/7/avatar?' in picture and 'authSig=' in picture
