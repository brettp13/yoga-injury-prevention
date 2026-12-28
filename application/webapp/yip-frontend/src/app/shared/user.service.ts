import { Injectable } from '@angular/core';

import { BehaviorSubject } from 'rxjs';

@Injectable()
export class UserService {
    // The paywall has been removed: the app no longer authenticates users.
    // This service is kept only so the existing content services can build the
    // (now ignored) Authorization header. The backend accepts all requests
    // without a token, so this value stays empty.
    token: BehaviorSubject<string> = new BehaviorSubject('');
}
