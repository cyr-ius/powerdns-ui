import { describeHttpContract } from '../../../testing/http-contract';
import { TokensService } from './tokens.service';

describe('TokensService', () => {
  describeHttpContract(TokensService, [
    { name: 'listTokens', call: s => s.listTokens(), method: 'GET', url: '/api/tokens' },
    { name: 'listAllTokens', call: s => s.listAllTokens(), method: 'GET', url: '/api/tokens/all' },
    {
      name: 'createToken without expiry',
      call: s => s.createToken('ci', '', ''),
      method: 'POST',
      url: '/api/tokens',
      // The server generates the token; no duration means a token without expiry.
      body: { name: 'ci', token: undefined, comment: undefined, duration_days: null },
    },
    {
      name: 'createToken for 90 days',
      call: s => s.createToken('ci', undefined, 'deploy', 90),
      method: 'POST',
      url: '/api/tokens',
      body: { name: 'ci', token: undefined, comment: 'deploy', duration_days: 90 },
    },
    {
      name: 'updateToken',
      call: s => s.updateToken(4, null),
      method: 'PATCH',
      url: '/api/tokens/4',
      body: { comment: null },
    },
    { name: 'deleteToken', call: s => s.deleteToken(4), method: 'DELETE', url: '/api/tokens/4' },
  ]);
});
