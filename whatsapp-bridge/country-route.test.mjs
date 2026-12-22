import test from 'node:test';
import assert from 'node:assert/strict';
import {assertCountryDestination,assertLinkedAccount} from './country-route.mjs';
test('Peru and Chile destinations remain isolated',()=>{
 assert.doesNotThrow(()=>assertCountryDestination('PE','51912345678'));
 assert.doesNotThrow(()=>assertCountryDestination('CL','56912345678'));
 assert.throws(()=>assertCountryDestination('PE','56912345678'));
 assert.throws(()=>assertCountryDestination('CL','51912345678'));
 assert.throws(()=>assertCountryDestination('XX','51912345678'));
 assert.throws(()=>assertCountryDestination('PE','51912345678@g.us'));
});
test('linked phone must match account country',()=>{
 assert.doesNotThrow(()=>assertLinkedAccount('PE','51912345678:4@s.whatsapp.net'));
 assert.doesNotThrow(()=>assertLinkedAccount('CL','56912345678@s.whatsapp.net'));
 assert.throws(()=>assertLinkedAccount('PE','56912345678:1@s.whatsapp.net'));
 assert.throws(()=>assertLinkedAccount('CL','51912345678@s.whatsapp.net'));
 assert.throws(()=>assertLinkedAccount('CL',undefined));
});
