import { describeHttpContract } from '../../../testing/http-contract';
import { TsigKeysService } from './tsig-keys.service';

describe('TsigKeysService', () => {
  describeHttpContract(TsigKeysService, [
    { name: 'getTsigKeys', call: s => s.getTsigKeys(), method: 'GET', url: '/api/tsigkeys' },
    {
      name: 'createTsigKey',
      call: s => s.createTsigKey({ name: 'xfr', algorithm: 'hmac-sha256' }),
      method: 'POST',
      url: '/api/tsigkeys',
      body: { name: 'xfr', algorithm: 'hmac-sha256' },
    },
    {
      name: 'deleteTsigKey',
      call: s => s.deleteTsigKey('xfr.'),
      method: 'DELETE',
      url: '/api/tsigkeys/xfr.',
    },
  ]);
});
