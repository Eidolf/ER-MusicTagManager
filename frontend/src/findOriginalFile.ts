import type { Album, MusicFile } from './types/music';

export function findOriginalFile(albums: Album[], file: MusicFile): MusicFile | undefined {
    for (const album of albums) {
        const found = album.files.find((candidate) => candidate.path === file.path);
        if (found) return found;
    }
    return undefined;
}
