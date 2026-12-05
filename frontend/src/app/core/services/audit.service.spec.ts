import { describeHttpContract } from '../../../testing/http-contract';
import { AuditService } from './audit.service';

describe('AuditService', () => {
  describeHttpContract(AuditService, [
    {
      name: 'listAuditLogs',
      call: s => s.listAuditLogs({ skip: 0, limit: 50, username: 'root', action: '' }),
      method: 'GET',
      url: '/api/admin/audit',
      params: { skip: '0', limit: '50', username: 'root' },
    },
    {
      name: 'countAuditLogs',
      call: s => s.countAuditLogs({ status: 'failure' }),
      method: 'GET',
      url: '/api/admin/audit/count',
      params: { status: 'failure' },
    },
    {
      name: 'getPdnsLogs',
      call: s => s.getPdnsLogs(),
      method: 'GET',
      url: '/api/admin/audit/pdns-logs',
    },
    {
      name: 'getSmtpSettings',
      call: s => s.getSmtpSettings(),
      method: 'GET',
      url: '/api/admin/audit/smtp',
    },
  ]);
});
