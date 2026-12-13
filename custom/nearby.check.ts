import assert from "node:assert/strict";
import { sortNearest, filterNearby, preserveOrder, knownDistance, type NearbyProfile } from "./nearby.ts";
const r = (id: number, distance: number | null): NearbyProfile => ({id, type:"rendered", distance});
const l = (id: number): NearbyProfile => ({id, type:"lazy"});
const ids = (p: readonly NearbyProfile[]) => p.map(x=>x.id);
const input = [r(1,12000),r(2,0),r(3,null),r(4,500),r(5,500),l(6),r(7,-1),r(8,NaN),r(9,Infinity)];
const cases: [string, () => void][] = [
    ["sort, zero, ties, missing and invalid distance", () => assert.deepEqual(ids(sortNearest(input)), [2,4,5,1,3,6,7,8,9])],
    ["no mutation", () => {sortNearest(input); assert.deepEqual(ids(input),[1,2,3,4,5,6,7,8,9]);}],
    ["inclusive radius and hidden unknown", () => assert.deepEqual(ids(filterNearby(input,500,false)),[2,4,5,6])],
    ["unknown toggle and radius", () => assert.deepEqual(ids(filterNearby(input,500,true)),[2,3,4,5,6,7,8,9])],
    ["unlimited distance", () => assert.deepEqual(ids(filterNearby(input,null,true)),ids(input))],
    ["preserve existing order on automatic refresh", () => { const next=preserveOrder([r(1,10),r(2,20),r(3,30)],[r(2,2),r(4,1),r(1,100),r(5,0)]); assert.deepEqual(ids(next),[1,2,5,4]); assert.equal(next[0].distance,100); }],
    ["next page only is sorted", () => assert.deepEqual(ids([...sortNearest([r(1,20),r(2,10)]),...sortNearest([r(3,1),r(4,2)])]),[2,1,3,4])],
    ["never derive a lazy distance", () => assert.equal(knownDistance({id:1,type:"lazy",distance:10}),null)],
];
for(const [name,run] of cases){run();console.log("PASS "+name)}
console.log(cases.length+"/"+cases.length+" passed");
