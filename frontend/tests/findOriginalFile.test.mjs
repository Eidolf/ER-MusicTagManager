import assert from 'node:assert/strict';
import test from 'node:test';
import { findOriginalFile } from '../src/findOriginalFile.ts';

test('finds the scanned file by path when filenames and sizes match', () => {
    const first = { path: '/first/01.flac', filename: '01.flac', size_bytes: 100, title: 'First' };
    const second = { path: '/second/01.flac', filename: '01.flac', size_bytes: 100, title: 'Second' };
    const albums = [{ files: [first] }, { files: [second] }];

    assert.equal(findOriginalFile(albums, { ...second, title: 'Updated' }), second);
    assert.equal(findOriginalFile(albums, { ...first, path: '/other/01.flac' }), undefined);
});
