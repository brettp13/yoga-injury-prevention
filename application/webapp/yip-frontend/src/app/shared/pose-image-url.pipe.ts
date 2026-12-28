import { Pipe, PipeTransform } from '@angular/core';

@Pipe({ name: 'poseImageUrl' })
export class PoseImageUrlPipe implements PipeTransform {
    transform(image: string | null | undefined): string | null {
        if (image == null) {
            return null;
        }

        const path = String(image).trim();
        if (!path) {
            return null;
        }

        return path.startsWith('/') ? path : '/' + path;
    }
}
