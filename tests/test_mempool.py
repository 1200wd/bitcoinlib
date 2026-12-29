# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Unit Tests for Mempool Client class
#    © 2026 December - 1200 Web Development <http://1200wd.com/>
#

import unittest
from types import SimpleNamespace
from bitcoinlib.services.baseclient import ClientError
from bitcoinlib.services.mempool import MempoolClient


class TestMempoolGettransactions(unittest.TestCase):
    address = '1HLoD9E4SDFFPDiYfNYnkBLQ85Y51J3Zb1'

    def mempool_client(self, confirmed, unconfirmed=0, first_page=50):
        # Answers like the mempool.space API: newest first, 'txs' is the first page, 'txs/chain' has 25 per page
        chain = [{'txid': 'tx%d' % n, 'status': {'confirmed': True}} for n in range(confirmed, 0, -1)]
        pool = [{'txid': 'new%d' % n, 'status': {'confirmed': False}} for n in range(unconfirmed, 0, -1)]
        base = 'address/%s/txs' % self.address

        def request(url_path, variables=None, method='get', post_data=''):
            if url_path == base:
                return (pool + chain)[:first_page]
            if url_path == base + '/chain':
                return chain[:25]
            if url_path.startswith(base + '/chain/'):
                start = [tx['txid'] for tx in chain].index(url_path.split('/')[-1]) + 1
                return chain[start:start + 25]
            raise ClientError('endpoint does not exist "/%s"' % url_path)

        client = MempoolClient('bitcoin', 'https://mempool.space/api/', 1)
        client.request = request
        client._parse_transaction = lambda tx: SimpleNamespace(txid=tx['txid'])
        return client

    def txids(self, client, after_txid='', limit=1000):
        return [t.txid for t in client.gettransactions(self.address, after_txid, limit)]

    def test_mempool_gettransactions_pages(self):
        for first_page in (25, 50):
            for total in (0, 1, 24, 25, 26, 49, 50, 51, 75, 77, 137):
                with self.subTest(first_page=first_page, total=total):
                    client = self.mempool_client(total, first_page=first_page)
                    expected = ['tx%d' % n for n in range(1, total + 1)]
                    self.assertListEqual(self.txids(client), expected)
                    self.assertListEqual(self.txids(client, limit=20), expected[:20])

    def test_mempool_gettransactions_after_txid(self):
        client = self.mempool_client(77)
        for n in (1, 10, 27, 28, 60, 76, 77):
            with self.subTest(after=n):
                expected = ['tx%d' % i for i in range(n + 1, 78)]
                self.assertListEqual(self.txids(client, 'tx%d' % n), expected)
                self.assertListEqual(self.txids(client, 'tx%d' % n, 5), expected[:5])

    def test_mempool_gettransactions_unconfirmed(self):
        # With 50 unconfirmed transactions there are no confirmed transactions on the first page
        for unconfirmed in (3, 50):
            with self.subTest(unconfirmed=unconfirmed):
                client = self.mempool_client(60, unconfirmed)
                expected = ['tx%d' % n for n in range(1, 61)] + ['new%d' % n for n in range(1, unconfirmed + 1)]
                self.assertListEqual(self.txids(client), expected)

    def test_mempool_gettransactions_too_many(self):
        client = self.mempool_client(5777)
        self.assertRaisesRegex(ClientError, "transactions to walk through", client.gettransactions, self.address)
        self.assertListEqual(self.txids(client, 'tx5775'), ['tx5776', 'tx5777'])


if __name__ == '__main__':
    unittest.main()
