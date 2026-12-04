import { Zone } from '../models/pdns.model';
import { buildPtrName, cidrToReverseZoneName, findBestReverseZone } from './dns-reverse.utils';

const zone = (name: string): Zone => ({ name }) as Zone;

describe('dns-reverse utils', () => {
  it.each([
    ['192.168.1.0/24', '1.168.192.in-addr.arpa.'],
    ['10.0.0.0/8', '10.in-addr.arpa.'],
    ['172.16.0.0/16', '16.172.in-addr.arpa.'],
    ['2001:db8::/32', '8.b.d.0.1.0.0.2.ip6.arpa.'],
    // A prefix between two boundaries gets the parent zone, which covers the whole network.
    ['10.1.16.0/20', '1.10.in-addr.arpa.'],
    ['10.128.0.0/9', '10.in-addr.arpa.'],
    ['192.168.1.128/25', '1.168.192.in-addr.arpa.'],
    ['2001:db8::/30', 'b.d.0.1.0.0.2.ip6.arpa.'],
    ['10.0.0.0/7', null],
    ['192.168.1.0', null],
    ['192.168.1/24', null],
  ])('names the reverse zone of %s', (cidr, expected) => {
    expect(cidrToReverseZoneName(cidr)).toBe(expected);
  });

  it('builds the PTR name of an IPv4 and of a compressed IPv6 address', () => {
    expect(buildPtrName('192.0.2.10')).toBe('10.2.0.192.in-addr.arpa.');
    expect(buildPtrName('2001:db8::1')).toBe(
      '1.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.0.8.b.d.0.1.0.0.2.ip6.arpa.'
    );
  });

  it('picks the most specific reverse zone of an address', () => {
    const zones = [
      zone('example.com.'),
      zone('168.192.in-addr.arpa.'),
      zone('1.168.192.in-addr.arpa.'),
    ];
    expect(findBestReverseZone('192.168.1.7', zones)?.name).toBe('1.168.192.in-addr.arpa.');
    expect(findBestReverseZone('192.168.2.7', zones)?.name).toBe('168.192.in-addr.arpa.');
    expect(findBestReverseZone('10.0.0.1', zones)).toBeNull();
  });
});
