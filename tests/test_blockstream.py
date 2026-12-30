# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Unit Tests for Blockstream Client class
#    © 2026 December - 1200 Web Development <http://1200wd.com/>
#

import unittest
from types import SimpleNamespace
from bitcoinlib.services.baseclient import ClientError
from bitcoinlib.services.blockstream import BlockstreamClient


class TestBlockstreamGettransactions(unittest.TestCase):
    address = '1HLoD9E4SDFFPDiYfNYnkBLQ85Y51J3Zb1'

    def blockstream_client(self, confirmed, unconfirmed=0):
        # Answers like the Esplora API: newest first, 'txs' has unconfirmed and the first 25 confirmed transactions
        chain = [{'txid': 'tx%d' % n, 'status': {'confirmed': True, 'block_height': 1000 + n}}
                 for n in range(confirmed, 0, -1)]
        pool = [{'txid': 'new%d' % n, 'status': {'confirmed': False}} for n in range(unconfirmed, 0, -1)]
        base = 'address/%s/txs' % self.address

        def request(url_path, variables=None, method='get', post_data=''):
            if url_path == 'blocks/tip/height':
                return 10000
            if url_path == base:
                return pool + chain[:25]
            if url_path == base + '/chain':
                return chain[:25]
            if url_path.startswith(base + '/chain/'):
                start = [tx['txid'] for tx in chain].index(url_path.split('/')[-1]) + 1
                return chain[start:start + 25]
            raise ClientError('unexpected request "%s"' % url_path)

        client = BlockstreamClient('bitcoin', 'https://blockstream.info/api/', 1)
        client.request = request
        client._parse_transaction = lambda tx: SimpleNamespace(txid=tx['txid'])
        return client

    def txids(self, client, after_txid='', limit=1000):
        return [t.txid for t in client.gettransactions(self.address, after_txid, limit)]

    def test_blockstream_gettransactions_limit(self):
        for total in (0, 1, 24, 25, 26, 49, 50, 51, 77):
            with self.subTest(total=total):
                client = self.blockstream_client(total)
                expected = ['tx%d' % n for n in range(1, total + 1)]
                self.assertListEqual(self.txids(client), expected)
                self.assertListEqual(self.txids(client, limit=20), expected[:20])

    def test_blockstream_gettransactions_after_txid(self):
        client = self.blockstream_client(77)
        for n in (1, 10, 27, 28, 52, 53, 76, 77):
            with self.subTest(after=n):
                expected = ['tx%d' % i for i in range(n + 1, 78)]
                self.assertListEqual(self.txids(client, 'tx%d' % n), expected)
                self.assertListEqual(self.txids(client, 'tx%d' % n, 5), expected[:5])

    def test_blockstream_gettransactions_unconfirmed(self):
        for confirmed in (0, 10, 60):
            with self.subTest(confirmed=confirmed):
                client = self.blockstream_client(confirmed, 3)
                expected = ['tx%d' % n for n in range(1, confirmed + 1)] + ['new1', 'new2', 'new3']
                self.assertListEqual(self.txids(client), expected)

    def test_blockstream_gettransactions_too_many(self):
        client = self.blockstream_client(5777)
        self.assertRaisesRegex(ClientError, "transactions to walk through", client.gettransactions, self.address)
        self.assertListEqual(self.txids(client, 'tx5775'), ['tx5776', 'tx5777'])

    def test_blockstream_gettransactions_too_many_outputs(self):
        # _parse_transaction returns False for these, do not leave a transaction out of the history silently
        client = self.blockstream_client(3)
        client._parse_transaction = lambda tx: False
        self.assertRaisesRegex(ClientError, "too many outputs", client.gettransactions, self.address)


if __name__ == '__main__':
    unittest.main()
