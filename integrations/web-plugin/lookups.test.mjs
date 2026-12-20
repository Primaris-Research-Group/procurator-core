import {test} from 'node:test';
import assert from 'node:assert/strict';
import {registerLookups,LOOKUP_TOOLS} from './lookups.mjs';
test('lookup tools are reads over the model socket with closed schemas',async()=>{
 const tools=[],calls=[];registerLookups({registerTool:t=>tools.push(t)},async(a,args,priv)=>{calls.push([a,args,priv]);return {ok:1};});
 assert.deepEqual(tools.map(t=>t.name),['places_search','npi_lookup','maps_travel_time','maps_directions']);   // 0.59.0: Google Routes
 for(const t of tools)assert.equal(t.parameters.additionalProperties,false);
 await tools[0].execute('1',{query:'CVS',near:'Miami'});assert.deepEqual(calls[0],['places_search',{query:'CVS',near:'Miami'},undefined]);
 await tools[1].execute('1',{last_name:'Rivera',state:'FL'});assert.equal(calls[1][0],'npi_lookup');
 await tools[2].execute('1',{origin:'A St',destination:'B St',mode:'transit'});assert.deepEqual(calls[2],['maps_travel_time',{origin:'A St',destination:'B St',mode:'transit'},undefined]);
 await tools[3].execute('1',{origin:'A St',destination:'B St'});assert.equal(calls[3][0],'maps_directions');
 assert.deepEqual(tools[2].parameters.required,['origin','destination']);
 assert.deepEqual(tools[2].parameters.properties.mode.enum,['drive','walk','bicycle','transit']);
 assert.equal(LOOKUP_TOOLS.length,4);
});
