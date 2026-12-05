import { describeHttpContract } from '../../../testing/http-contract';
import { AdminService } from './admin.service';

describe('AdminService', () => {
  describeHttpContract(AdminService, [
    { name: 'listUsers', call: s => s.listUsers(), method: 'GET', url: '/api/admin/users' },
    {
      name: 'updateUser',
      call: s => s.updateUser(3, { is_active: false }),
      method: 'PATCH',
      url: '/api/admin/users/3',
      body: { is_active: false },
    },
    {
      name: 'resetPassword',
      call: s => s.resetPassword(3, 'Correct-Horse9!'),
      method: 'POST',
      url: '/api/admin/users/3/reset-password',
      body: { new_password: 'Correct-Horse9!' },
    },
    { name: 'deleteUser', call: s => s.deleteUser(3), method: 'DELETE', url: '/api/admin/users/3' },
    {
      name: 'setAccountUsers',
      call: s => s.setAccountUsers(2, [3, 4]),
      method: 'PUT',
      url: '/api/admin/accounts/2/users',
      body: { user_ids: [3, 4] },
    },
    {
      name: 'deleteAccount',
      call: s => s.deleteAccount(2),
      method: 'DELETE',
      url: '/api/admin/accounts/2',
    },
    {
      name: 'getOidcSettings',
      call: s => s.getOidcSettings(),
      method: 'GET',
      url: '/api/admin/oidc',
    },
    {
      name: 'updateRecordType',
      call: s => s.updateRecordType(5, { enabled: false }),
      method: 'PATCH',
      url: '/api/admin/record-types/5',
      body: { enabled: false },
    },
  ]);
});
