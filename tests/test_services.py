# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Unit Tests for Service Class
#    © 2018-2026 June - 1200 Web Development <http://1200wd.com/>
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

import unittest
import logging
from types import SimpleNamespace
try:
    import mysql.connector
    import psycopg
    from psycopg import sql
    # from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
except ImportError as e:
    print("Could not import all modules. Error: %s" % e)
    # from psycopg2cffi import compat  # Use for PyPy support
    # compat.register()
    pass  # Only necessary when mysql or postgres is used
from bitcoinlib.services.services import *
from bitcoinlib.services.baseclient import ClientError
from bitcoinlib.services.sochain import SoChainClient
from bitcoinlib.encoding import to_hexstring
from tests.test_custom import CustomAssertions

_logger = logging.getLogger(__name__)
MAXIMUM_ESTIMATED_FEE_DIFFERENCE = 3.00  # Maximum difference from average estimated fee before test_estimatefee fails.
# Use value above >0, and 1 for 100%

CACHE_DBNAME1 = 'bitcoinlib_cache_unittest1'
CACHE_DBNAME2 = 'bitcoinlib_cache_unittest2'
# FIXME: Mariadb for cache database does not work due to problem with BLOB indexing
# if os.getenv('UNITTEST_DATABASE') == 'mysql' or os.getenv('UNITTEST_DATABASE') == 'mariadb':
#     DATABASE_CACHE_UNITTESTS = 'mariadb://root:root@localhost:3306/%s' % CACHE_DBNAME1
#     DATABASE_CACHE_UNITTESTS2 = 'mariadb://root:root@localhost:3306/%s' % CACHE_DBNAME2
if os.getenv('UNITTEST_DATABASE') == 'postgresql':
    DATABASE_CACHE_UNITTESTS = 'postgresql+psycopg://postgres:postgres@localhost:5432/%s' % CACHE_DBNAME1
    DATABASE_CACHE_UNITTESTS2 = 'postgresql+psycopg://postgres:postgres@localhost:5432/%s' % CACHE_DBNAME2
else:
    DATABASE_CACHE_UNITTESTS =  os.path.join(str(BCL_DATABASE_DIR), CACHE_DBNAME1) + '.sqlite'
    DATABASE_CACHE_UNITTESTS2 = os.path.join(str(BCL_DATABASE_DIR), CACHE_DBNAME2) + '.sqlite'

DATABASES_CACHE = [
    DATABASE_CACHE_UNITTESTS,
    DATABASE_CACHE_UNITTESTS2,
]

TIMEOUT_TEST = 5


# Wrapper class for the Service client: Set cache_uri, timeout and ignore provider priority
class ServiceTest(Service):

    def __init__(self, network=DEFAULT_NETWORK, min_providers=1, max_providers=1, providers=None,
                 timeout=TIMEOUT_TEST, cache_uri=DATABASE_CACHE_UNITTESTS, ignore_priority=True,
                 exclude_providers=None, max_errors=SERVICE_MAX_ERRORS, strict=True):
        super(self.__class__, self).__init__(network, min_providers, max_providers, providers, timeout, cache_uri,
                                             ignore_priority, exclude_providers, max_errors, strict)


class TestService(unittest.TestCase, CustomAssertions):

    def test_service_transaction_get_raw_testnet(self):
        tx_id = 'd3c7fbd3a4ca1cca789560348a86facb3bb21dcd75ed38e85235fb6a32802955'
        raw_tx = '0100000001a3919372c9807d92507289d71bdd38f10682a49c47e50dc0136996b43d8aa54e010000006a47304402201f6e' \
                 '18f4532e14f328bc820cb78c53c57c91b1da9949fecb8cf42318b791fb38022045e78c9e55df1cf3db74bfd52ff2add2b5' \
                 '9ba63e068680f0023e6a80ac9f51f401210239a18d586c34e51238a7c9a27a342abfb35e3e4aa5ac6559889db1dab2816e' \
                 '9dfeffffff023ef59804000000001976a914af8e14a2cecd715c363b3a72b55b59a31e2acac988ac90940d000000000019' \
                 '76a914f0d34949650af161e7cb3f0325a1a8833075165088acb7740f00'
        self.assertEqual(raw_tx, ServiceTest(network='testnet').getrawtransaction(tx_id))

    def test_service_transaction_get_raw_testnet4(self):
        tx_id = '619c9db8597dc8aaaa37569e25930efa04c9aef7b604b1b8a26bd4f086b2785c'
        raw_tx = ('010000000001010000000000000000000000000000000000000000000000000000000000000000ffffffff095100062f4'
                  '077697a2fffffffff0200f2052a010000001976a9140a59837ccd4df25adc31cdad39be6a8d97557ed688ac0000000000'
                  '000000266a24aa21a9ede2f61c3f71d1defd3fa999dfa36953755c690689799962b48bebd836974e8cf90120000000000'
                  '000000000000000000000000000000000000000000000000000000000000000')
        self.assertEqual(raw_tx, ServiceTest(network='testnet4').getrawtransaction(tx_id))

    def test_service_transaction_get_raw_bitcoin(self):
        tx_id = 'b7feea5e7c79d4f6f343b5ca28fa2a1fcacfe9a2b7f44f3d2fd8d6c2d82c4078'
        raw_tx = '01000000010000000000000000000000000000000000000000000000000000000000000000ffffffff5d0342fe06244d69' \
                 '6e656420627920416e74506f6f6c20626a31312f4542312f4144362f432058d192b6fabe6d6defcf958e3cf9814240e00f' \
                 'a5e36e8cc319cd8141e20890607ccb1954e64843d804000000000000003914000057190200ffffffff013b33b158000000' \
                 '001976a914338c84849423992471bffb1a54a8d9b1d69dc28a88ac00000000'
        self.assertEqual(raw_tx, ServiceTest().getrawtransaction(tx_id))

    def test_service_transaction_get_raw_litecoin(self):
        tx_id = '832518d58e9678bcdb9fe0e417a138daeb880c3a2ee1fb1659f1179efc383c25'
        raw_tx = '01000000018d3a15210548821144e323b9138226926ec66e5f79a3871d4cdefde479a5e076000000006b48304502201952' \
                 '093e6082574209150659b294c8e634a30c469fd3dff97a38c8e9ea641d9a022100a9621d0f9d05cbbe274309689bc9086b' \
                 '795bc67751f1572eddb47c6ae029cda0012102461acd52a39d260be22c18780def2bb77255abd4c3ea4fd65673ad302492' \
                 '1c62ffffffff02b5055501000000001976a914cfb8e7aafe540a0b1b56e686145c8bb48d34391588ac00e1f50500000000' \
                 '1976a914c1b1668730f13dd1772977e8ce96e3f5f78d290388ac00000000'
        self.assertEqual(raw_tx, ServiceTest(network='litecoin').getrawtransaction(tx_id))


    def test_service_sendrawtransaction(self):
        raw_tx = \
         '010000000108004b4c0394a211d4ec0d344b70bf1e3b1ce1731d11d1d30279ab0c0f6d9fd7000000006c493046022100ab18a72f7' \
         '87e4c8ea5d2f983b99df28d27e13482b91fd6d48701c055af92f525022100d1c26b8a779896a53a026248388896501e724e46407f' \
         '14a4a1b6478d3293da24012103e428723c145e61c35c070da86faadaf0fab21939223a5e6ce3e1cfd76bad133dffffffff0240420' \
         'f00000000001976a914bbaeed8a02f64c9d40462d323d379b8f27ad9f1a88ac905d1818000000001976a914046858970a72d33817' \
         '474c0e24e530d78716fc9c88ac00000000'
        srv = ServiceTest(network='testnet')
        try:
            srv.sendrawtransaction(raw_tx)
        except ServiceError:
            pass
        for provider in srv.errors:
            # print("Provider %s" % provider)
            prov_error = str(srv.errors[provider])
            if isinstance(srv.errors[provider], Exception) or 'response [429]' in prov_error \
                    or 'response [503]' in prov_error:
                pass
            elif provider == 'blockcypher.testnet':
                self.assertIn('has already been spent', prov_error)
            elif provider == 'chain.so':
                self.assertIn('are still available to spend', prov_error)

    def test_service_get_balance(self):
        srv = ServiceTest(min_providers=3)
        srv.getbalance('15gHNr4TCKmhHDEG31L2XFNvpnEcnPSQvd')
        prev = None
        if len(srv.results) < 2:
            self.fail("Only 1 or less service providers found, nothing to compare. Errors %s" % srv.errors)
        for provider in srv.results:
            # print("Provider %s" % provider)
            balance = srv.results[provider]
            if prev is not None and balance != prev:
                self.fail("Different address balance from service providers: %d != %d" % (balance, prev))
            else:
                prev = balance

    def test_service_get_balance_litecoin(self):
        srv = ServiceTest(min_providers=3, network='litecoin')
        srv.getbalance('Lct7CEpiN7e72rUXmYucuhqnCy5F5Vc6Vg')
        prev = None
        if len(srv.results) < 2:
            self.skipTest("Only 1 or less service providers found, nothing to compare. Errors %s" % srv.errors)
        for provider in srv.results:
            # print("Provider %s" % provider)
            balance = srv.results[provider]
            if prev is not None and balance != prev:
                self.fail("Different address balance from service providers: %d != %d" % (balance, prev))
            else:
                prev = balance

    def test_service_address_conversion(self):
        srv = ServiceTest(min_providers=2, network='litecoin_legacy')
        srv.getbalance('3N59KFZBzpnq4EoXo2cDn2GKjX1dfkv1nB')
        for r in srv.results:
            self.assertEqual(srv.results[r], 95510000)

    def test_service_get_utxos(self):
        expected_dict = {
            'txid': '9cd7b51b7b9421d70549c765c254fe8682a123cae7b979d6f18d386cfa55cef8',
            'output_n': 0,
            'block_height': 478371,
            'address': '1Mxww5Q2AK3GxG4R2KyCEao6NJXyoYgyAx',
            'date': datetime(2017, 7, 31, 6, 0, 52),
            'value': 190000}
        srv = ServiceTest(min_providers=3)
        srv.getutxos('1Mxww5Q2AK3GxG4R2KyCEao6NJXyoYgyAx')
        for provider in srv.results:
            # print("Provider %s" % provider)
            self.assertDictEqualExt(srv.results[provider][0], expected_dict, ['date', 'block_height'])

    def test_service_get_utxos_after_txid(self):
        srv = ServiceTest(min_providers=3, timeout=10)
        txid = '9ae79dd82aa05c66ac76aeffc2fe07e579978c57ce5537115864548da0768d58'
        srv.getutxos('1HLoD9E4SDFFPDiYfNYnkBLQ85Y51J3Zb1',
                     after_txid='9293869acee7d90661ee224135576b45b4b0dbf2b61e4ce30669f1099fecac0c')
        for provider in srv.results:
            # print("Testing provider %s" % provider)
            self.assertEqual(srv.results[provider][0]['txid'], txid)

    def test_service_get_utxos_litecoin(self):
        srv = ServiceTest(network='litecoin', min_providers=3)
        srv.getutxos('Lct7CEpiN7e72rUXmYucuhqnCy5F5Vc6Vg')
        txid = '832518d58e9678bcdb9fe0e417a138daeb880c3a2ee1fb1659f1179efc383c25'
        for provider in srv.results:
            # print("Provider %s" % provider)
            self.assertEqual(srv.results[provider][0]['txid'], txid)

    def test_service_estimatefee(self):
        srv = ServiceTest(min_providers=3)
        srv.estimatefee()
        if len(srv.results) < 2:
            self.fail("Only 1 or less service providers found, no fee estimates to compare. Errors %s" % srv.errors)
        feelist = list(srv.results.values())
        average_fee = sum(feelist) / float(len(feelist))

        # Normalize with dust amount, to avoid errors on small differences
        dust = Network().dust_amount
        for provider in srv.results:
            # print("Provider %s" % provider)
            if srv.results[provider] < average_fee and average_fee - srv.results[provider] > dust:
                srv.results[provider] += dust
            elif srv.results[provider] > average_fee and srv.results[provider] - average_fee > dust:
                srv.results[provider] -= dust

        for provider in srv.results:
            value = srv.results[provider]
            if not value:
                self.fail("Provider '%s' returns fee estimate of zero" % provider)
            fee_difference_from_average = (abs(value - average_fee) / average_fee)
            if fee_difference_from_average > MAXIMUM_ESTIMATED_FEE_DIFFERENCE:
                self.fail("Estimated fee of provider '%s' is %.1f%% different from average fee" %
                          (provider, fee_difference_from_average * 100))

    def test_estimatefee_litecoin(self):
        srv = ServiceTest(min_providers=3, network='litecoin')
        srv.estimatefee()
        if len(srv.results) < 2:
            self.skipTest("Only 1 or less service providers found, no fee estimates to compare")
        feelist = list(srv.results.values())
        average_fee = sum(feelist) / float(len(feelist))
        for provider in srv.results:
            value = srv.results[provider]
            if not value:
                self.fail("Provider '%s' returns fee estimate of zero" % provider)
            fee_difference_from_average = (abs(value - average_fee) / average_fee)
            if fee_difference_from_average > MAXIMUM_ESTIMATED_FEE_DIFFERENCE:
                self.fail("Estimated fee of provider '%s' is %.1f%% different from average fee" %
                          (provider, fee_difference_from_average * 100))

    def test_service_gettransactions(self):
        txid = '6961d06e4a921834bbf729a94d7ab423b18ddd92e5ce9661b7b871d852f1db74'
        address = '1Lj1M4zGHgiMJRCZcSR1tj11Q5Bkis197w'
        block_height = 300000
        input_total = 4534802265
        output_total = 4534776015
        fee = 26250
        status = 'confirmed'
        size = 523
        input0 = {
            'address': '1Lj1M4zGHgiMJRCZcSR1tj11Q5Bkis197w',
            'index_n': 0,
            'output_n': 1,
            'prev_txid': '4cb83c6611df40118c39a471419887a2a0aad42fc9e41d8c8790a18d6bd7daef',
            'value': 3200955
        }
        input2 = {
            'address': '1E1MxdfLkv1TZWQRkCtszxEVnrxwRBByZP',
            'index_n': 2,
            'output_n': 1,
            'prev_txid': 'fa422d9fbac6a344af5656325acde172cd5714ebddd2f35068d3f265095add52',
            'value': 4527385460
        }

        srv = ServiceTest(min_providers=3)
        srv.gettransactions(address)
        for provider in srv.results:
            # print("Testing: %s" % provider)
            res = srv.results[provider]
            t = [r for r in res if r.txid == txid][0]

            # Compare transaction
            if t.block_height:
                self.assertEqual(t.block_height, block_height,
                                 msg="Unexpected block height for %s provider" % provider)
            self.assertEqual(t.input_total, input_total, msg="Unexpected input_total %d for %s provider" % (
                t.input_total, provider))
            self.assertEqual(t.fee, fee, msg="Unexpected fee for %s provider" % provider)
            self.assertEqual(t.output_total, output_total, msg="Unexpected output_total %d for %s provider" % (
                t.output_total, provider))

            self.assertEqual(t.status, status, msg="Unexpected status for %s provider" % provider)
            if t.size:
                self.assertEqual(t.size, size, msg="Unexpected transaction size for %s provider" % provider)
            self.assertTrue(t.verify())

            # Remove extra field from input dict and compare inputs and outputs
            r_inputs = [
                {key: inp[key] for key in ['address', 'index_n', 'output_n', 'prev_txid', 'value']}
                for inp in [i.as_dict() for i in t.inputs]
            ]

            if provider in ['blockchaininfo']:  # Some providers do not provide previous hashes
                r_inputs[0]['prev_txid'] = '4cb83c6611df40118c39a471419887a2a0aad42fc9e41d8c8790a18d6bd7daef'
                r_inputs[2]['prev_txid'] = 'fa422d9fbac6a344af5656325acde172cd5714ebddd2f35068d3f265095add52'
            self.assertEqual(r_inputs[0], input0, msg="Unexpected transaction input values for %s provider" % provider)
            self.assertEqual(r_inputs[2], input2, msg="Unexpected transaction input values for %s provider" % provider)

    def test_service_gettransactions_after_txid(self):
        res = ServiceTest(timeout=TIMEOUT_TEST).\
            gettransactions('bc1qj9hlju59t0m4389033r2x8mlxwc86qgqm9flm626sd22cdhfs9jsyrrp6q',
                            after_txid='bd430d52f35166a7dd6251c73a48559ad8b5f41b6c5bc4a6c4c1a3e3702f4287')
        self.assertEqual(res[0].txid, 'cab75da6d7fe1531c881d4efdb4826410a2604aa9e6442ab12a08363f34fb408')

    def test_service_gettransactions_after_txid_litecoin(self):
        res = ServiceTest('litecoin').gettransactions(
            'LhVR1yL8cEjPJsiuVnqjEfeGCEtS25jE2J',
            after_txid='c44967c6db6fa3c1307f9a98bbe0308aa29d99330ada866192735b31bcb0d53f')
        self.assertEqual(res[0].txid, 'e0c1e90fa2195869905e90d4fa644082dfd0523540c13baea0c7a4e246ef40e4')

    def test_service_gettransactions_addresslist_error(self):
        self.assertRaisesRegex(ServiceError, "Address parameter must be of type text",
                               ServiceTest().gettransactions,
                                ['1LGJzocooaciEtsxEVAajLhCymCXNvPoLh', '19KedreX9aR64fN7tnNzVLVFHQAUL6dLzr'])

    def test_service_gettransaction(self):
        expected_dict = {
            'block_hash': '000000000000000000f3ae4004e9bcc39b3d4dc0f342b76a1830ee8607b7f00a',
            'inputs': [
                {
                    'value': 299889,
                    'output_n': 51,
                    'prev_txid': 'fa7b29d0e1cf62c79749c977dd9b3fedcfa348e696600f2240206eedaccbb309',
                    'double_spend': False,
                    'index_n': 0,
                    'script_type': 'sig_pubkey',
                    'address': '1CCBgvQdqPHGrRJxpKEnjJkgFp5UsDYvWD'
                },
                {
                    'value': 1000022,
                    'output_n': 0,
                    'prev_txid': '512f4363ccb28d04d47edd684840cc074f2a3b625838909a6074d277883b9f83',
                    'double_spend': False,
                    'index_n': 1,
                    'script_type': 'sig_pubkey',
                    'address': '1Hw3ZTxMqVK3jgmJSod4LF5XFbDVYc3EZP'
                },
                {
                    'value': 219439,
                    'output_n': 55,
                    'prev_txid': '0ccd49e93261c9dd2bee124d90849677e93f789d2dc83013bfb0643beb962733',
                    'double_spend': False,
                    'index_n': 2,
                    'script_type': 'sig_pubkey',
                    'address': '1CCBgvQdqPHGrRJxpKEnjJkgFp5UsDYvWD'
                },
                {
                    'value': 219436,
                    'output_n': 56,
                    'prev_txid': '1b110073aed6637f9a492ceaac45d2b978b75f0139df0401032ad68c0944d38c',
                    'double_spend': False,
                    'index_n': 3,
                    'script_type': 'sig_pubkey',
                    'address': '1CCBgvQdqPHGrRJxpKEnjJkgFp5UsDYvWD'
                },
                {
                    'value': 110996,
                    'output_n': 50,
                    'prev_txid': 'a2d613e5a649102672462aa6a09e3e833769f5a85a65a8844acc723c07a8991d',
                    'double_spend': False,
                    'index_n': 4,
                    'script_type': 'sig_pubkey',
                    'address': '1CCBgvQdqPHGrRJxpKEnjJkgFp5UsDYvWD'
                },
                {
                    'value': 602,
                    'output_n': 2434,
                    'prev_txid': 'd8505b78a4cddbd058372443bbce9ea74a313c27c586b7bbe8bc3825b7c7cbd7',
                    'double_spend': False,
                    'index_n': 5,
                    'script_type': 'sig_pubkey',
                    'address': '1CCBgvQdqPHGrRJxpKEnjJkgFp5UsDYvWD'
                }
            ],
            'locktime': 478952,
            'input_total': 1850384,
            'network': 'bitcoin',
            'status': 'confirmed',
            'version': 2,
            'outputs':
                [
                    {
                        'spent': True,
                        'value': 1000032,
                        'script_type': 'p2pkh',
                        'address': '15witRoAeoSKgBLVA27oj1F2KQ1Sg1bjNz',
                        'output_n': 0
                    },
                    {
                        'spent': True,
                        'value': 845308,
                        'script_type': 'p2pkh',
                        'address': '1PTJHj3jzbfcRg6LauAAV6Qirs5VUe8M6C',
                        'output_n': 1,
                    }
                ],
            'fee': 5044,
            'block_height': 478953,
            'output_total': 1845340,
            'size': 964,
            'hash': '2ae77540ec3ef7b5001de90194ed0ade7522239fe0fc57c12c772d67274e2700',
            'date': datetime(2017, 8, 4, 5, 17, 27)
        }

        srv = ServiceTest(network='bitcoin', min_providers=3, exclude_providers=['electrumx'])

        # Get transactions by hash
        srv.gettransaction('2ae77540ec3ef7b5001de90194ed0ade7522239fe0fc57c12c772d67274e2700')

        for provider in srv.results:
            # print("Comparing provider %s" % provider)
            self.assertTrue(srv.results[provider].verify())
            self.assertDictEqualExt(srv.results[provider].as_dict(), expected_dict,
                                    ['block_hash', 'block_height', 'spent', 'value'])

    def test_service_gettransactions_litecoin(self):
        txid = '832518d58e9678bcdb9fe0e417a138daeb880c3a2ee1fb1659f1179efc383c25'
        address = 'Lct7CEpiN7e72rUXmYucuhqnCy5F5Vc6Vg'
        block_height = 400003
        input_total = 122349237
        output_total = 122349237
        fee = 0
        status = 'confirmed'
        size = 226
        input0 = {
            'address': 'Lg9fq8MQLF3MLhUzrVSphzBvWRV8CsX7bW',
            'index_n': 0,
            'output_n': 0,
            'prev_txid': '76e0a579e4fdde4c1d87a3795f6ec66e92268213b923e3441182480521153a8d',
            'value': 122349237
        }

        srv = ServiceTest(min_providers=3, network='litecoin')
        srv.gettransactions(address)
        for provider in srv.results:
            # print("Provider %s" % provider)
            res = srv.results[provider]
            txs = [r for r in res if r.txid == txid]
            t = txs[0]
            self.assertTrue(t.verify())

            # Compare transaction
            if t.block_height:
                self.assertEqual(t.block_height, block_height,
                                 msg="Unexpected block height for %s provider" % provider)
            self.assertEqual(t.input_total, input_total, msg="Unexpected input_total %d for %s provider" % (
                t.input_total, provider))
            self.assertEqual(t.fee, fee, msg="Unexpected fee for %s provider" % provider)
            self.assertEqual(t.output_total, output_total, msg="Unexpected output_total %d for %s provider" % (
                t.output_total, provider))

            self.assertEqual(t.status, status, msg="Unexpected status for %s provider" % provider)
            if t.size:
                self.assertEqual(t.size, size, msg="Unexpected transaction size for %s provider" % provider)

            # Remove extra field from input dict and compare inputs and outputs
            r_inputs = [
                {key: inp[key] for key in ['address', 'index_n', 'output_n', 'prev_txid', 'value']}
                for inp in [i.as_dict() for i in t.inputs]
            ]
            if provider in ['blockchaininfo']:  # Some providers do not provide previous hashes
                r_inputs[0]['prev_txid'] = '4cb83c6611df40118c39a471419887a2a0aad42fc9e41d8c8790a18d6bd7daef'
                r_inputs[2]['prev_txid'] = 'fa422d9fbac6a344af5656325acde172cd5714ebddd2f35068d3f265095add52'
            self.assertEqual(r_inputs[0], input0, msg="Unexpected transaction input values for %s provider" % provider)

    def test_service_gettransactions_testnet4(self):
        address = 'tb1qmtrlx4srl87dtcj73ue5gv39907e8n3qu8rs79'
        srv = ServiceTest(network='testnet4')
        txs = srv.gettransactions(address)
        txids = [tx.txid for tx in txs]
        self.assertIn(txs[0].txid, txids)
        self.assertIn(txs[1].txid, txids)

    def test_service_gettransaction_coinbase(self):
        expected_dict = {
            'block_hash': '0000000000000000002d966c99d68245b20468dc9c2a7a776a836add03362199',
            'block_height': 500834,
            'coinbase': True,
            'date': datetime(2017, 12, 24, 13, 16, 30),
            'flag': 1,
            'hash': '68104dbd6819375e7bdf96562f89290b41598df7b002089ecdd3c8d999025b13',
            'inputs': [
                {'address': '',
                 'index_n': 0,
                 'prev_txid': '0000000000000000000000000000000000000000000000000000000000000000',
                 'public_key': [],
                 'script_type': 'coinbase',
                 'sequence': 4294967295,
                 'value': 0
                 }
            ],
            'locktime': 0,
            'network': 'bitcoin',
            'output_total': 1717718311,
            'outputs': [
                {'address': '18cBEMRxXHqzWWCxZNtU91F5sbUNKhL5PX',
                 'output_n': 0,
                 'public_key_hash': '536ffa992491508dca0354e52f32a3a7a679a53a',
                 'script': '76a914536ffa992491508dca0354e52f32a3a7a679a53a88ac',
                 'script_type': 'p2pkh',
                 'value': 1717718311,
                 'spent': True,
                 'spending_txid': '3dce59e01ac169d384b603e9884c871a34c2c02000e4afb3f83ba7c2cc7a25dd',
                 'spending_index_n': 0,
                 },
                {'address': '',
                 'output_n': 1,
                 'public_key_hash': '',
                 'script': '6a24aa21a9ed8e77dfd1d42865e64f1d5ef40f74eeb2ad21c8c40c71f6e615a7c1fcb7701629',
                 'script_type': 'nulldata',
                 'value': 0
                 },
            ],
            'status': 'confirmed',
            'version': 1
        }
        srv = ServiceTest(network='bitcoin', min_providers=3)

        # Get transactions by hash
        srv.gettransaction('68104dbd6819375e7bdf96562f89290b41598df7b002089ecdd3c8d999025b13')

        for provider in srv.results:
            _logger.info("Comparing provider %s" % provider)
            for o in srv.results[provider].outputs:
                if o.spending_txid == '':
                    o.spending_txid = None
            self.assertDictEqualExt(srv.results[provider].as_dict(), expected_dict,
                                    ['block_hash', 'block_height', 'spent', 'spending_txid', 'spending_index_n',
                                     'flag'])

    def test_service_gettransaction_coinbase_legacy(self):
        srv = ServiceTest(network='bitcoin')
        t = srv.gettransaction('fc27565334c7faa7ceeb457dfb5c8ba459e42c1cd8551a99af41f336fc4fd64d')
        self.assertEqual(t.inputs[0].prev_txid, b'\0' * 32)
        self.assertEqual(t.witness_type, 'legacy')
        self.assertEqual(t.inputs[0].encoding, 'base58')

    def test_service_gettransaction_segwit_p2wpkh(self):
        expected_dict = {
            'block_hash': '00000000000000000006e7007407805af2bfb386439e570f5310bb97cdcf0352',
            'block_height': 547270,
            'coinbase': False,
            'date': datetime(2018, 10, 25, 16, 30, 46),
            'fee': 2662,
            'witness_type': 'segwit',
            'hash': '299dab85f10c37c6296d4fb10eaa323fb456a5e7ada9adf41389c447daa9c0e4',
            'input_total': 506323064,
            'inputs':
                [{
                    'address': 'bc1qpjnaav9yvane7qq3a7efq6nw229g6gh09jzlvc',
                    'index_n': 0,
                    'output_n': 1,
                    'prev_txid': '444c4a42da547711063be57eecb48cd92d1a6d4afbc64a57e75b69d74df59eb9',
                    'public_hash': '0ca7deb0a467679f0011efb2906a6e528a8d22ef',
                    'script_code': '76a9140ca7deb0a467679f0011efb2906a6e528a8d22ef88ac',
                    'sequence': 4294967295,
                    'sigs_required': 1,
                    'locking_script': '76a9140ca7deb0a467679f0011efb2906a6e528a8d22ef88ac',
                    'value': 506323064}
                ],
            'locktime': 0,
            'network': 'bitcoin',
            'output_total': 506320402,
            'outputs':
                [{
                    'address': 'bc1qly3xxn4qqfeyy8lakmcc0y6kqg2eu96srjzycu',
                    'output_n': 0,
                    'public_hash': 'f922634ea00272421ffdb6f187935602159e1750',
                    'script': '0014f922634ea00272421ffdb6f187935602159e1750',
                    'value': 506320402}
                ],
            'size': 191,
        }
        srv = ServiceTest(network='bitcoin', min_providers=3)
        srv.gettransaction('299dab85f10c37c6296d4fb10eaa323fb456a5e7ada9adf41389c447daa9c0e4')

        for provider in srv.results:
            # print("\nComparing provider %s" % provider)
            self.assertDictEqualExt(srv.results[provider].as_dict(), expected_dict,
                                    ['block_hash', 'block_height', 'spent', 'value', 'flag'])

    def test_service_gettransaction_large_p2sh(self):
        srv = ServiceTest(timeout=TIMEOUT_TEST)
        txid = 'c5b0bce9acfcd32961493a7f1ae1dcfc4371f56ebdcbd23d6125875a845eb33d'
        t = srv.gettransaction(txid)
        self.assertEqual(t.txid, txid)
        self.assertTrue(t.verify())

    def test_service_gettransaction_nulldata(self):
        nulldata_str = b'jK0\nfrom bitcoinlib.transactions import Output\nfrom bitcoinlib.wallets import'
        srv = ServiceTest(timeout=TIMEOUT_TEST)
        t = srv.gettransaction('c6960cd3a688db18550c06b08ed744382cfc9abce63cf6f97981e4b61bba81dc')
        self.assertEqual(t.outputs[0].lock_script, nulldata_str)

    def test_service_gettransaction_segwit_coinbase(self):
        txid = 'ed7e0ecceb6c4d6f10ca935d8dc037921f9855fd46a2e51d82f76dd5ec564a3a'
        srv = ServiceTest(network='bitcoin', strict=False)
        t = srv.gettransaction(txid)
        self.assertTrue(t.verify())
        self.assertTrue(t.inputs[0].valid)

    # FIXME: Disable for now, lack of working service providers
    # def test_service_network_litecoin_legacy(self):
    #     txid = 'bac36bcf8f0f27752d6fa6909e49d710d95b575fa41cf7802b01291c71b30c21'
    #     address = 'LVqLipGhyQ1nWtPPc8Xp3zn6JxcU1Hi8eG'
    #     srv = ServiceTest(network='litecoin_legacy')
    #     tx = srv.gettransaction(txid)
    #     self.assertEqual(tx.inputs[0].address, '3HbvJBjPxJ1wGYHiUJBkfmZziZohzhQhmy')
    #
    #     balance = srv.getbalance(address)
    #     self.assertEqual(balance, 1080900000)
    #
    #     utxos = srv.getutxos(address)
    #     self.assertIn(txid, [utxo['txid'] for utxo in utxos])

    def test_service_blockcount(self):
        # Test 4 bitcoins providers for now. Skip result for first provider with lowest blockcount.
        for nw in ['bitcoin']:
            srv = ServiceTest(min_providers=4, cache_uri='', network=nw)
            srv.blockcount()
            delta = 5
            heights = sorted(list(srv.results.values()))
            self.assertAlmostEqual(heights[1], heights[-1], delta=delta,
                                   msg=f"Inconsistent blockcount results {srv.results}")

    def test_service_max_providers(self):
        srv = ServiceTest(max_providers=1, cache_uri='')
        srv._blockcount = None
        srv.blockcount()
        self.assertEqual(srv.resultcount, 1)

    def test_service_errors(self):
        self.assertRaisesRegex(ServiceError, "Provider 'unknown_provider' not found in provider definitions",
                                Service, providers='unknown_provider')

    def test_service_mempool(self):
        txid = 'ed7e0ecceb6c4d6f10ca935d8dc037921f9855fd46a2e51d82f76dd5ec564a3a'
        srv = ServiceTest(min_providers=10, strict=False)
        srv.mempool(txid)
        for provider in srv.results:
            # print("Mempool: Comparing btc provider %s" % provider)
            self.assertListEqual(srv.results[provider], [])

        txid = 'b348f416ff86b28652c2e7f961fbcb1a6099fbb398c6e902e37b680208498d77'
        srv = ServiceTest(min_providers=3, network='litecoin')
        srv.mempool(txid)
        for provider in srv.results:
            # print("Mempool: Comparing ltc provider %s" % provider)
            self.assertListEqual(srv.results[provider], [])

    def test_service_getblock_id(self):
        srv = ServiceTest(min_providers=3, timeout=TIMEOUT_TEST, cache_uri='')
        srv.getblock('0000000000000a3290f20e75860d505ce0e948a1d1d846bec7e39015d242884b', parse_transactions=False)
        for provider in srv.results:
            blk = srv.results[provider]
            if blk['bits']:
                self.assertEqual(blk['bits'], 436956491)
            self.assertEqual(blk['height'], 150000)
            self.assertEqual(blk['merkle_root'], 'be0b136f2f3db38d4f55f1963f0acac506d637b3c27a4c42f3504836a4ec52b1')
            if blk['nonce']:
                self.assertEqual(blk['nonce'], 1796110725)
            if blk['prev_block']:
                self.assertEqual(blk['prev_block'], '00000000000008df4269884f1d3bfc2aed3ea747292abb89be3dc3faa8c5d26f')
            self.assertEqual(blk['time'], 1319118291)
            self.assertEqual(blk['tx_count'], 10)
            self.assertEqual(len(blk['txs']), 10)
            if blk['version']:
                self.assertEqual(blk['version'], 1)
            self.assertEqual(blk['txs'][9],
                             '13e3167d46334600b59a5aa286dd02147ac33e64bfc2e188e1f0c0a442182584')

    def test_service_getblock_height(self):
        srv = ServiceTest(timeout=TIMEOUT_TEST, cache_uri='')
        b = srv.getblock(599999, parse_transactions=True, limit=3)
        # print("Test getblock using provider %s" % list(srv.results.keys())[0])
        self.assertEqual(b.height, 599999)
        self.assertEqual(to_hexstring(b.block_hash), '00000000000000000003ecd827f336c6971f6f77a0b9fba362398dd867975645')
        self.assertEqual(to_hexstring(b.merkle_root), 'ca13ce7f21619f73fb5a062696ec06a4427c6ad9e523e7bc1cf5287c137ddcea')
        self.assertEqual(b.nonce_int, 687352075)
        if list(srv.results.keys())[0] != 'blockchair':
            self.assertEqual(to_hexstring(b.prev_block), '00000000000000000006c6a3fdbfe651c87e207ca0109749899a6116baa33bf0')
        self.assertEqual(b.time, 1571443335)
        self.assertEqual(b.tx_count, 3394)
        self.assertEqual(b.version_int, 536928256)
        self.assertEqual(b.bits_int, 387294044)

        t1 = b.transactions[1]
        self.assertEqual(t1.txid, '23d7e1fb5c6749c00cb9f0f0c993e0b92c477f095658a8fdaa07ed706209b288')
        self.assertEqual(t1.size, 246)
        # self.assertEqual(t1.fee, 84000)
        self.assertEqual(t1.locktime, 0)
        self.assertEqual(t1.inputs[0].address, '3Fe8L5dUaRn4uLHQLsfUGSJAT6S23Wtk47')
        self.assertEqual(to_hexstring(t1.inputs[0].prev_txid),
                 'a3cc61610b3a662fd3d3d6b4bf15c6a295cb8246f90e8fe132852f8265a4713b')
        self.assertEqual(t1.outputs[1].address, '3ADMeKFFJB4cNJ3mYNGTsaFv85ad5ZcjHu')
        # self.assertEqual(t1.outputs[1].value, 8638768306)

    def test_service_getblock_parse_tx_paging(self):
        srv = ServiceTest(timeout=1, cache_uri='')
        b = srv.getblock(120000, parse_transactions=True, limit=25, page=2)
        if not b:
            self.skipTest(f"Skipping test_service_getblock_parse_tx_paging")
        print("Test getblock using provider %s" % list(srv.results.keys())[0])
        self.assertEqual(to_hexstring(b.block_hash),
                         '0000000000000e07595fca57b37fea8522e95e0f6891779cfd34d7e537524471')
        self.assertEqual(b.height, 120000)
        self.assertEqual(to_hexstring(b.merkle_root),
                         '6dbba50b72ad0569c2449090a371516e3865840e905483cac0f54d96944eee28')
        self.assertEqual(b.tx_count, 56)
        self.assertEqual(b.transactions[0].txid, '3420b2c059781f5ee772836b5207860ccf5f958a2c045161270f11eaf004c335')
        self.assertEqual(b.transactions[3].txid, '31f429a9b22ab93ab4548ab3b9b245f1e9e09407d66cb397244e07fa337264e7')

    # Disable for now due to lack of working providers
    # def test_service_getblock_parse_tx_paging_last_page(self):
    #     # Exclude providers not accepting pagination options
    #     srv = ServiceTest(timeout=TIMEOUT_TEST, cache_uri='', exclude_providers=['mempool', 'blockstream'])
    #     b = srv.getblock(336454, limit=5, page=58)
    #     self.assertEqual(len(b.transactions), 2)

    def test_service_getblock_litecoin(self):
        srv = ServiceTest(timeout=TIMEOUT_TEST, network='litecoin', cache_uri='')
        b = srv.getblock(1000000, parse_transactions=True, limit=2)
        # print("Test getblock using provider %s" % list(srv.results.keys())[0])
        self.assertEqual(b.height, 1000000)
        self.assertEqual(to_hexstring(b.block_hash), '8ceae698f0a2d338e39b213eb9c253a91a270ca6451a4d9bba7bf2c9e637dfda')
        self.assertEqual(to_hexstring(b.merkle_root),
                         '8473ff4c3ae380d9d1bf0f1f0b5c389676d3a3877923c0a23e9b21388624c5ab')
        # self.assertEqual(b['nonce'], 282613863)
        if list(srv.results.keys())[0] != 'blockchair.litecoin':
            self.assertEqual(to_hexstring(b.prev_block),
                             'a08b044b936d9e6bdf496a562eb1325fc131fce3cc13a270417d96551054bc30')
        self.assertEqual(b.time, 1464536851)
        self.assertEqual(b.tx_count, 18)
        # self.assertEqual(b['version'], 4)

        if b.transactions and len(b.transactions) > 1:
            t1 = b.transactions[1]
            self.assertEqual(t1.txid, '6e7bfce6aee69312629b1f60afe6dcef02f367207642f2dc380a554c21181eb2')
            self.assertEqual(t1.size, 225)
            self.assertEqual(t1.fee, 200000)
            self.assertEqual(t1.locktime, 0)
            self.assertEqual(t1.inputs[0].address, 'LQW7Swb2rqW1HSNoqcxeQqqyzN9ZrLHux8')
            self.assertEqual(to_hexstring(t1.inputs[0].prev_txid), 'd4668ec9fe59feee65e6800b186a89b8c8fe16fda966139'
                                                                   '3037e4ccb5c439abe')
            self.assertEqual(t1.outputs[1].address, 'LMY9Uc2rLjPwf3trcUvsT7QNs7NeyGcbY3')
            self.assertEqual(t1.outputs[1].value, 10000000000)

    def test_service_getrawblock(self):
        srv = ServiceTest()
        rb = '010000003747479c453ab1a5ca7b44db3a283ebedd8cd68b510ddbeba57e3b5b00000000b76ab5df9ccc1bc5725cbf0a014d689' \
             '9fe6dc15089e61068f4945ac25c970518d3767649ffff001d37e9a13d0101000000010000000000000000000000000000000000' \
             '000000000000000000000000000000ffffffff0804ffff001d02a708ffffffff0100f2052a0100000043410468c05213a45afe3' \
             '9ca018044e77e7c30dfdac7b6ed1fcf7bb9176514c1f3d8da7483979441bce524de1ab4b1223b14aaae7bb1e2f5b0efa26cacd4' \
             '92739d2fb7ac00000000'
        prb = srv.getrawblock(1200)
        self.assertEqual(prb, rb)

    def test_service_isspent(self):
        srv = ServiceTest(exclude_providers=['electrumx'])   # ElectrumX does not index old blocks
        self.assertFalse(srv.isspent('9b0fc92260312ce44e74ef369f5c66bbb85848f2eddd5a7a1cde251e54ccfdd5', 0))
        self.assertTrue(srv.isspent('b51104386fa9422f04fffaa09f76b69fc17f91238c93e10f58eafaaf671db6d4', 0))

    def test_service_isspent2(self):
        srv = ServiceTest()
        self.assertTrue(srv.isspent('303b3378408a20f1b7d5934dee61eaac61a12869c62ecfa008c02c0489a19cd4', 0))
        self.assertFalse(srv.isspent('608edaf2848e288f3bbb0374ba5ed8366315a7bec5d7a60626dbfd8ba21a23f0', 2))

    def test_service_isspent_litecoin(self):
        srv = ServiceTest(network='litecoin')
        self.assertFalse(srv.isspent('a74c2b8c5206a39e2f0becf86f296ab9b3a29259c225471c9dabfbb87b6b5d4a', 1))
        self.assertTrue(srv.isspent('1941cd1a901b3692d2b1d6c337460745c6045c1c4a4a18b0895e5bfc137b6c60', 0))

    def test_service_getinfo(self):
        srv = ServiceTest()
        res = srv.getinfo()
        fields = [k for k, _ in res.items()]
        self.assertListEqual(sorted(fields), ['blockcount', 'chain', 'difficulty', 'hashrate', 'mempool_size'])

    # Temporary disable unittest - all service provider have issues
    # def test_service_getinfo_litecoin(self):
    #     srv = ServiceTest(network='litecoin')
    #     res = srv.getinfo()
    #     if not res:
    #         print(srv.errors)
    #     fields = [k for k, _ in res.items()]
    #     self.assertListEqual(sorted(fields), ['blockcount', 'chain', 'difficulty', 'hashrate', 'mempool_size'])

    def test_service_getinputvalues(self):
        rawtx = '02000000000101cb5f7b25dbf8106c6df0083d97e36690ba95c6477bdae2b9fa487115f259b3b60000000000ffffffff' \
                '01d07e0100000000001600142e141b3fadd7882aeceb857e754808113f5568e2024930460221009e8e33fc0c918ee200' \
                '09d7c1f461cd56ae83d121d38e7929b159104b62832136022100f261ca17f65bc5dc175eda20003084e6f3158c4570e7' \
                '4163b8890d6888cce604012103ff27f8e30cb98ab7e7406821b4775158792b8f1deccaaf993f826a471a2fb1b800000000'
        t = Transaction.parse_hex(rawtx)
        self.assertEqual(t.inputs[0].value, 0)
        srv = ServiceTest(network='testnet')
        srv.getinputvalues(t)
        self.assertEqual(t.inputs[0].value, 99000)
        self.assertTrue(t.verify())

    def test_service_transaction_unconfirmed(self):
        srv = ServiceTest()
        txids = srv.mempool()
        if not txids:
            self.skipTest("Skip unconfirmed transaction test: none found")
        t = srv.gettransaction(txids[0])
        if not t:
            self.skipTest("Skip unconfirmed transaction test: no unconfirmed transactions found or could not "
                          "successfully connect to service provider")
        if t.status != 'unconfirmed':
            self.skipTest("Skip unconfirmed transaction test: tx already confirmed")
        self.assertFalse(t.confirmations)
        self.assertIsNone(t.date)
        self.assertIsNone(t.block_height)

    def test_service_exclude_providers(self):
        srv = ServiceTest(network='testnet', cache_uri='')
        providers = [srv.providers[pi]['provider'] for pi in srv.providers]
        try:
            srv2 = ServiceTest(network='testnet', exclude_providers=providers[1:], cache_uri='')
        except ServiceError:
            self.skipTest("Blockcount for provider %s was not successful" % providers[0])
        self.assertEqual(len(srv2.providers), 1)


class TestServiceCache(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if os.getenv('UNITTEST_DATABASE') == 'postgresql':
            try:
                con = psycopg.connect(user='postgres', host='localhost', password='postgres', autocommit=True)
                cur = con.cursor()
                try:
                    cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(CACHE_DBNAME1)))
                    cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(CACHE_DBNAME2)))
                    cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(CACHE_DBNAME1)))
                    cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(CACHE_DBNAME2)))
                except:
                    pass
                cur.close()
                con.close()
            except Exception:
                pass
        # elif os.getenv('UNITTEST_DATABASE') == 'mysql':
        #     con = mysql.connector.connect(user='root', host='localhost', password='root')
        #     cur = con.cursor()
        #     cur.execute("DROP DATABASE IF EXISTS {}".format(CACHE_DBNAME1))
        #     cur.execute("DROP DATABASE IF EXISTS {}".format(CACHE_DBNAME2))
        #     cur.execute("CREATE DATABASE {}".format(CACHE_DBNAME1))
        #     cur.execute("CREATE DATABASE {}".format(CACHE_DBNAME2))
        #     con.commit()
        #     cur.close()
        #     con.close()
        else:
            if os.path.isfile(DATABASE_CACHE_UNITTESTS):
                try:
                    os.remove(DATABASE_CACHE_UNITTESTS)
                except:
                    pass
            if os.path.isfile(DATABASE_CACHE_UNITTESTS2):
                try:
                    os.remove(DATABASE_CACHE_UNITTESTS2)
                except:
                    pass

    def test_service_cache_getbalance_keeps_addresslist(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        srv.blockcount = lambda: 900000
        srv._provider_execute = lambda method, addresses: 7 * len(addresses)
        cached = ['1CounterpartyXXXXXXXXXXXXXXXUWLpVr', '1BitcoinEaterAddressDontSendf59kuE']
        addresslist = cached + ['1111111111111111111114oLvT2']
        for address in cached:
            srv.cache.store_address(address, last_block=900000, balance=100)
        self.assertEqual(srv.getbalance(addresslist), 207)
        self.assertEqual(srv.getbalance(addresslist), 207)

    def test_service_cache_transactions(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        address = '1JQ7ybfFBoWhPJpjoihezpeAjd2xv9nXaN'
        # Get 2 transactions, nothing in cache
        res = srv.gettransactions(address, limit=2)
        self.assertGreaterEqual(len(res), 2)
        self.assertEqual(srv.results_cache_n, 0)
        self.assertEqual(res[0].txid, '2ac5145f6e7c47c2ec57ede85ad842b3d9f826feaebf2b00f861359fed3ba4a7')

        # Get 10 transactions, 2 in cache rest from service providers
        res = srv.gettransactions(address, limit=10)
        self.assertEqual(len(res), 10)
        self.assertGreaterEqual(srv.results_cache_n, 2)

        # Get 10 transactions, all from cache
        res = srv.gettransactions(address, limit=10)
        self.assertEqual(len(res), 10)
        self.assertEqual(srv.results_cache_n, 10)
        self.assertEqual(list(srv.results.values()), [])

        ca = srv.getcacheaddressinfo(address)
        self.assertEqual(ca['address'], address)

    def test_service_cache_gettransaction(self):
        srv = ServiceTest(network='litecoin_testnet', cache_uri=DATABASE_CACHE_UNITTESTS2)
        txid = 'b6533d361daac291f64fff32a5c157a4785b423ce36e2eac27117879f93973da'

        t = srv.gettransaction(txid)
        self.assertEqual(srv.results_cache_n, 0)
        self.assertEqual(t.fee, 6680)

        t = srv.gettransaction(txid)
        self.assertEqual(srv.results_cache_n, 1)
        self.assertEqual(t.fee, 6680)

        rawtx = srv.getrawtransaction(txid)
        self.assertEqual(srv.results_cache_n, 1)
        self.assertEqual(rawtx, '0100000001ce18990b7a14afaf00eef179852daf07a7eb0eaaf90ae92393220fcd6fd899a101000000'
                                'db00483045022100bdcd0f4713b35872154c94e65fe65946abf60ef9b6b307479981dbec546b22ce02'
                                '20156d537a93b174392e23360c4336785362de1028c9400ef298252c9006cdb01501483045022100b5'
                                'f876fdd2a6200bed1f15b9eba213e24fb3b9707b07ba8f24ef06bf8e774018022002165eeb777463a6'
                                'e1bceb0d2c29c2ad3aa46b639b744520020e1a028c66bc3c0147522102a6126cabab675799a7f8022d'
                                'c756b40fd5226c8ebe3c279e4f5aebc034b6d48d21039b904498e7702692b72b265dfb0221994bb850'
                                '5ee50837aba768083b3a25aba952aeffffffff0240787d010000000017a914d9f17035fdd2180e4e67'
                                'de2c17d63c218948780a875022d64ead01000017a91494d0071ed66b6584650440fdc6dfc2916a119b'
                                '068700000000')

    def test_service_cache_transactions_after_txid(self):
        # Do not store anything in cache if after_txid is used
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2, exclude_providers=['mempool', 'electrumx'])
        address = '12spqcvLTFhL38oNJDDLfW1GpFGxLdaLCL'
        res = srv.gettransactions(address,
                                  after_txid='5f31da8f47a5bd92a6929179082c559e8acc270a040b19838230aab26309cf2d')
        self.assertGreaterEqual(len(res), 1)
        self.assertGreaterEqual(srv.results_cache_n, 0)
        res = srv.gettransactions(address)
        self.assertGreaterEqual(len(res), 1)
        self.assertGreaterEqual(srv.results_cache_n, 0)
        res = srv.gettransactions(address,
                                  after_txid='5f31da8f47a5bd92a6929179082c559e8acc270a040b19838230aab26309cf2d')
        self.assertGreaterEqual(len(res), 1)
        self.assertGreaterEqual(srv.results_cache_n, 1)

        # Test utxos
        utxos = srv.getutxos(address)
        self.assertGreaterEqual(len(utxos), 1)
        self.assertGreaterEqual(srv.results_cache_n, 1)

    def test_service_cache_transaction_coinbase(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        t = srv.gettransaction('68104dbd6819375e7bdf96562f89290b41598df7b002089ecdd3c8d999025b13')
        if t:
            self.assertGreaterEqual(srv.results_cache_n, 0)
            srv.gettransaction('68104dbd6819375e7bdf96562f89290b41598df7b002089ecdd3c8d999025b13')
            self.assertGreaterEqual(srv.results_cache_n, 1)

    def test_service_cache_transaction_segwit_database(self):
        for db_uri in DATABASES_CACHE:
            srv = ServiceTest(cache_uri=db_uri, network='bitcoin')
            rawtx \
                = "020000000001012d83146744d37b0aa13b609a206206860d550e911882c89afabc3abaeebc5f7d0100000000ffffffff01" \
                  "cb2500000000000017a914da4540e3b144eb0c6d3be573fba0ffab3887c6138702473044022067be0a16037511c15b310b" \
                  "cad2e8d40d36680f4bffbfb1f76a170ac552df8aaf0220110024eb5d17a4b3c3928d3c2ca28bb023b4ee3348004a79632a" \
                  "03613ed6a3b50121031811df1f3cc40e1f8bb0e1cd4dbf86a897be03cc8cbddbfa136a1e6f84b540f500000000"
            # Get transaction from provider, should be added to cache
            t = srv.gettransaction('656333aa98d6207de1eb59e029850b649935e6ef2e5f90bc8834a13333b90963')
            self.assertEqual(t.raw_hex(), rawtx)
            # Get transaction from cache
            t = srv.gettransaction('656333aa98d6207de1eb59e029850b649935e6ef2e5f90bc8834a13333b90963')
            self.assertGreaterEqual(srv.results_cache_n, 1)
            self.assertEqual(t.raw_hex(), rawtx)

    def test_service_cache_with_latest_tx_query(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        address = 'bc1qxfrgfhs49d7dtcfzlhp7f7cwsp8zpp60hywp0f'
        after_txid = '13401ad121c8ae91e18b4bb0db5d8f350a2b0b5ddd5ca26165137bf07fefad90'
        srv.gettransaction('4156e78f347e47d2ccdd4a19614d958c6e4502d09a68f63ed0c72691f63a5028')
        txs = srv.gettransactions(address, limit=5)
        self.assertGreaterEqual(len(txs), 5)
        txs = srv.gettransactions(address, after_txid=after_txid, limit=5)
        self.assertGreaterEqual(len(txs), 5)

    def test_service_cache_correctly_update_spent_info(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        srv.gettransactions('1KoAvaL3wfpcNvGCQYkqFJG9Ccqm52sZHa', limit=1)
        txs = srv.gettransactions('1KoAvaL3wfpcNvGCQYkqFJG9Ccqm52sZHa')
        self.assertTrue(txs[0].outputs[0].spent)

    def test_service_cache_getblock_hash(self):

        def check_block_128594(b):
            self.assertEqual(b.height, 128594)
            self.assertEqual(to_hexstring(b.block_hash),
                             '0000000000001a7dcac3c01bf10c5d5fe53dc8cc4b9c94001662e9d7bd36f6cc')
            self.assertEqual(to_hexstring(b.merkle_root),
                             '36cbe8252102410779271e8e325183f63ed9c18534ebc13ef4220f57ae2a9c17')
            self.assertEqual(b.nonce_int, 423727070)
            self.assertEqual(to_hexstring(b.prev_block),
                             '000000000000166d87b745a1d2af24f51c4b98021f8c027954711ce45f2024b3')
            self.assertEqual(b.time, 1307204137)
            self.assertEqual(b.tx_count, 93)
            self.assertEqual(b.version_int, 1)
            self.assertEqual(b.transactions[0].txid, '85249ed3a9526b980e9b7c37b0be9a8fb6bd4462418d7dd808ad702a00777577')

        for cache_db in DATABASES_CACHE:
            srv = ServiceTest(cache_uri=cache_db, exclude_providers=['blockchair', 'bitcoind'])
            b = srv.getblock('0000000000001a7dcac3c01bf10c5d5fe53dc8cc4b9c94001662e9d7bd36f6cc', limit=1)
            # print("Test getblock with hash using provider %s" % list(srv.results.keys())[0])
            check_block_128594(b)
            self.assertEqual(srv.results_cache_n, 0)

            # Now retrieve from cache
            bc = srv.getblock('0000000000001a7dcac3c01bf10c5d5fe53dc8cc4b9c94001662e9d7bd36f6cc', limit=1)
            self.assertEqual(srv.results_cache_n, 1)
            check_block_128594(bc)

    def test_service_cache_disabled(self):
        srv = ServiceTest(cache_uri='')
        srv.gettransaction('eeb0c4bae63970f2ece284bcc871098942d5aff1d960398e523a9b339d25f73e')
        self.assertEqual(srv.results_cache_n, 0)
        srv.gettransaction('eeb0c4bae63970f2ece284bcc871098942d5aff1d960398e523a9b339d25f73e')
        self.assertEqual(srv.results_cache_n, 0)

    def test_service_cache_transaction_p2sh_p2wpkh_input(self):
        txid = '6ab6432a6b7b04ecc335c6e8adccc45c25f46e33752478f0bcacaf3f1b61ad92'
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        t = srv.gettransaction(txid)
        self.assertEqual(t.size, 249)
        self.assertEqual(t.inputs[0].witness_type, 'p2sh-segwit')
        self.assertEqual(srv.results_cache_n, 0)
        t2 = srv.gettransaction(txid)
        self.assertEqual(t2.size, 249)
        self.assertEqual(srv.results_cache_n, 1)

    def test_service_cache_transaction_index(self):
        srv = ServiceTest(cache_uri=DATABASE_CACHE_UNITTESTS2)
        srv.getblock(104444, parse_transactions=True)
        t = srv.gettransaction('d7795eb181ef87a35298e8689cabf852e831824ded4c23b1a7f711df119a6599')
        if not srv.results_cache_n:
            self.skipTest('Transaction not indexed for selected provider')
        self.assertEqual(t.index, 5)

    def test_service_cache_parse_p2pk_output(self):
        public_key = bytes.fromhex(
            '04cc090a4ede41ce9a1b57ccfa1454e0bad8fbf37c9de615d4209ce376e9842a'
            '489db3563f7b5e399cf2bb17b4d21d7eb63c7e4969e5e59fbdfec325d5de814870'
        )
        lock_script = bytes([len(public_key)]) + public_key + b'\xac'
        cached_transaction = SimpleNamespace(
            locktime=0,
            version=1,
            network_name='bitcoin',
            fee=0,
            txid=bytes.fromhex('85249ed3a9526b980e9b7c37b0be9a8fb6bd4462418d7dd808ad702a00777577'),
            date=None,
            confirmations=0,
            block_height=128594,
            witness_type=SimpleNamespace(value='legacy'),
            index=0,
            nodes=[SimpleNamespace(
                is_input=False,
                value=5000200000,
                address='12EncLsg14DTP63aqNcykbG4dNSd7c7ipK',
                script=lock_script,
                spent=False,
                index_n=0,
                ref_txid=None,
                ref_index_n=None,
            )],
        )

        transaction = Cache._parse_db_transaction(cached_transaction)
        self.assertEqual(transaction.outputs[0].address, '12EncLsg14DTP63aqNcykbG4dNSd7c7ipK')
        self.assertEqual(transaction.outputs[0].script_type, 'p2pk')
        self.assertEqual(transaction.outputs[0].lock_script, lock_script)


class TestServiceSoChain(unittest.TestCase):
    # SoChain client with recorded API answers, so no requests are sent

    TX_SEGWIT = {
        'hash': '656333aa98d6207de1eb59e029850b649935e6ef2e5f90bc8834a13333b90963', 'confirmations': 323744,
        'size': 192, 'version': 2, 'locktime': 0, 'block_height': 647888, 'time': 1599899974, 'fee': '0.00016881',
        'block_hash': '0000000000000000000b8752666376c87b54f70abe68b08a308dfc46433a38b7',
        'inputs': [{
            'value': '0.00026556', 'address': 'bc1ql6mzaellqgjm6dcyzx88602a23z98hxmk2cgfa', 'scriptSig': {'hex': ''},
            'witness': ['3044022067be0a16037511c15b310bcad2e8d40d36680f4bffbfb1f76a170ac552df8aaf0220110024eb5d17a4'
                        'b3c3928d3c2ca28bb023b4ee3348004a79632a03613ed6a3b501',
                        '031811df1f3cc40e1f8bb0e1cd4dbf86a897be03cc8cbddbfa136a1e6f84b540f5'],
            'previous_output': {'hash': '7d5fbceeba3abcfa9ac88218910e550d860662209a603ba10a7bd3446714832d',
                                'index': 1}}],
        'outputs': [{
            'value': '0.00009675', 'script': {'hex': 'a914da4540e3b144eb0c6d3be573fba0ffab3887c61387'},
            'spent': {'hash': '4f763bac12fb8839db9b558869e2b0288f2ab2a5f5acec6e06200c58c4b2a56b', 'index': 0}}]
    }
    TX_RBF_TAPROOT = {
        'hash': 'e5be8dbde7d93a1f82eebed0100b13aa283753806c2728a2dd599427b57d2da3', 'confirmations': 2345,
        'size': 181, 'version': 2, 'locktime': 154340, 'block_height': 154341, 'time': 1790666259, 'fee': '0.00002620',
        'block_hash': '000000005e40528d6a895d5851eb6169c8df0732d4a12291278763f42a265cb3',
        'inputs': [{
            'value': '173.76735269', 'address': 'tb1p25zx90rxjcjspcn2grpvklea30s3qqcuh56cxuky3culsazyfllsy0tyyt',
            'scriptSig': {'hex': ''},
            'witness': ['21a394abdd7c3c57408309a0118b851be692a4e1bff4230c3783cae8f65909b4ac94d6bc5b20c438a746ff0ed511'
                        'ebb7a2093b5f18681bdc5cc3e254464ea589'],
            'previous_output': {'hash': 'ab7a235c435fca994bf38933d696b661dbcbd618fe76145fd36348cc7c3cccd2',
                                'index': 1}}],
        'outputs': [
            {'value': '173.75732649', 'script': {'hex': '001453508d75b97ba48a270e8f6b21c3a25e522fa846'},
             'spent': {'hash': '6dba5cce3dc44bc23e152d673f6ed13dca7a97748737f28afffb8d186a531ca6', 'index': 0}},
            {'value': '0.01000000', 'script': {'hex': '0014ac9fbe1d722fc9c2534e8e078217e86f5c67037c'}, 'spent': None}]
    }

    @staticmethod
    def sochain_client(network, provider_coin_id, answers):
        client = SoChainClient(network, 'https://sochain.com/api/v3/', 100000000, '', provider_coin_id)

        def request(url_path, variables=None, method='get'):
            cursor = (variables or {}).get('cursor')
            return {'status': 'success', 'data': answers[(url_path, cursor)]}

        client.request = request
        return client

    def test_service_sochain_transaction(self):
        txid = '656333aa98d6207de1eb59e029850b649935e6ef2e5f90bc8834a13333b90963'
        rawtx = '020000000001012d83146744d37b0aa13b609a206206860d550e911882c89afabc3abaeebc5f7d0100000000ffffffff01' \
                'cb2500000000000017a914da4540e3b144eb0c6d3be573fba0ffab3887c6138702473044022067be0a16037511c15b310b' \
                'cad2e8d40d36680f4bffbfb1f76a170ac552df8aaf0220110024eb5d17a4b3c3928d3c2ca28bb023b4ee3348004a79632a' \
                '03613ed6a3b50121031811df1f3cc40e1f8bb0e1cd4dbf86a897be03cc8cbddbfa136a1e6f84b540f500000000'
        client = self.sochain_client('bitcoin', 'BTC', {('transaction/BTC/' + txid, None): self.TX_SEGWIT})
        self.assertEqual(client.getrawtransaction(txid), rawtx)
        t = client.gettransaction(txid)
        self.assertEqual(t.txid, txid)
        self.assertEqual(t.raw_hex(), rawtx)
        self.assertTrue(t.verify())
        self.assertEqual(t.inputs[0].value, 26556)
        self.assertEqual(t.inputs[0].address, 'bc1ql6mzaellqgjm6dcyzx88602a23z98hxmk2cgfa')
        self.assertEqual(t.fee, 16881)
        self.assertEqual(t.block_height, 647888)
        self.assertEqual(t.status, 'confirmed')
        self.assertTrue(t.outputs[0].spent)
        self.assertEqual(t.outputs[0].spending_txid, '4f763bac12fb8839db9b558869e2b0288f2ab2a5f5acec6e06200c58c4b2a56b')

    def test_service_sochain_transaction_sequence(self):
        # The answer has no input sequence numbers, they are found by matching the transaction ID
        txid = 'e5be8dbde7d93a1f82eebed0100b13aa283753806c2728a2dd599427b57d2da3'
        rawtx = '02000000000101d2cc3c7ccc4863d35f1476fe18d6cbdb61b696d63389f34b99ca5f435c237aab0100000000fdffffff02' \
                'a9a3ac0b0400000016001453508d75b97ba48a270e8f6b21c3a25e522fa84640420f0000000000160014ac9fbe1d722fc9' \
                'c2534e8e078217e86f5c67037c014021a394abdd7c3c57408309a0118b851be692a4e1bff4230c3783cae8f65909b4ac94' \
                'd6bc5b20c438a746ff0ed511ebb7a2093b5f18681bdc5cc3e254464ea589e45a0200'
        client = self.sochain_client('testnet4', 'BTCTEST',
                                     {('transaction/BTCTEST/' + txid, None): self.TX_RBF_TAPROOT})
        self.assertEqual(client.getrawtransaction(txid), rawtx)
        t = client.gettransaction(txid)
        self.assertEqual(t.inputs[0].sequence, 0xfffffffd)
        # Taproot input: address taken from the answer
        self.assertEqual(t.inputs[0].address, 'tb1p25zx90rxjcjspcn2grpvklea30s3qqcuh56cxuky3culsazyfllsy0tyyt')
        self.assertEqual(t.outputs[1].address, 'tb1q4j0mu8tj9lyuy56w3crcy9lgdawxwqmuh6r2ws')
        self.assertFalse(t.outputs[1].spent)

    def test_service_sochain_transaction_sequence_unknown(self):
        # Input sequence number 0x00ffffff is not tried, so the client raises an error and Service tries another
        # provider
        txid = '23d7e1fb5c6749c00cb9f0f0c993e0b92c477f095658a8fdaa07ed706209b288'
        tx = {
            'hash': txid, 'confirmations': 371634, 'size': 246, 'version': 1, 'locktime': 0, 'block_height': 599999,
            'time': 1571443335, 'fee': '0.00084000',
            'block_hash': '00000000000000000003ecd827f336c6971f6f77a0b9fba362398dd867975645',
            'inputs': [{
                'value': '101.38852306', 'address': '3Fe8L5dUaRn4uLHQLsfUGSJAT6S23Wtk47',
                'scriptSig': {'hex': '1600148abcdbc5922083fc6c7f495f579b2f7fb438342e'},
                'witness': ['304402204edf5b9790570839ee700945082f29a929de91a3fd1e61ee3f8da501556a0a9b0220607ec39ece5c'
                            '7c8f5d43ecc1eee74bc21cf8c4158b2224ccdf8b245d71e7744f01',
                            '031b0137dc44f562983225ce25bf77f9b4ec78b060d5f3891f0371b43c58b770db'],
                'previous_output': {'hash': 'a3cc61610b3a662fd3d3d6b4bf15c6a295cb8246f90e8fe132852f8265a4713b',
                                    'index': 1}}],
            'outputs': [
                {'value': '15.00000000', 'script': {'hex': '00145e4851db69e240a8b05a4c1245c8492b64a20456'},
                 'spent': {'hash': '20a5ec0e56f28f75c009b3f1827afa014deddbf5fef47fc0718af86d425c846c', 'index': 0}},
                {'value': '86.38768306', 'script': {'hex': 'a9145d7df25c2450ec89921906cdcd981a1f6962269687'},
                 'spent': {'hash': 'e883e01a5eac10686ac68d159706eb720c7906d88f607debea3e78476d9dd497', 'index': 0}}]
        }
        client = self.sochain_client('bitcoin', 'BTC', {('transaction/BTC/' + txid, None): tx})
        self.assertRaisesRegex(ClientError, "input sequence numbers unknown", client.gettransaction, txid)
        self.assertRaisesRegex(ClientError, "input sequence numbers unknown", client.getrawtransaction, txid)

        # With the input's sequence number in the answer, it is rebuilt as it is
        tx['inputs'][0]['sequence'] = 0x00ffffff
        client = self.sochain_client('bitcoin', 'BTC', {('transaction/BTC/' + txid, None): tx})
        t = client.gettransaction(txid)
        self.assertEqual(t.inputs[0].sequence, 0x00ffffff)
        self.assertEqual(t.txid, txid)

    def test_service_sochain_gettransactions(self):
        # Address history is listed newest first, gettransactions returns the oldest first after after_txid
        address = 'bc1ql6mzaellqgjm6dcyzx88602a23z98hxmk2cgfa'
        path = 'transactions/BTC/' + address
        client = self.sochain_client('bitcoin', 'BTC', {
            (path, None): {'transactions': [{'hash': 'tx5'}, {'hash': 'tx4'}, {'hash': 'tx3'}], 'next_cursor': 'c2'},
            (path, 'c2'): {'transactions': [{'hash': 'tx3'}, {'hash': 'tx2'}, {'hash': 'tx1'}], 'next_cursor': None},
        })
        client.gettransaction = lambda txid: txid
        self.assertEqual(client.gettransactions(address), ['tx1', 'tx2', 'tx3', 'tx4', 'tx5'])
        self.assertEqual(client.gettransactions(address, limit=2), ['tx1', 'tx2'])
        self.assertEqual(client.gettransactions(address, after_txid='tx2'), ['tx3', 'tx4', 'tx5'])
        self.assertEqual(client.gettransactions(address, after_txid='tx4'), ['tx5'])

    def test_service_sochain_getbalance(self):
        # Exact amounts, also above the precision of floats
        address = 'D96yvResbPjbv71A8yR2w3mkwGiYFJkaFQ'
        client = self.sochain_client('dogecoin', 'DOGE', {
            ('balance/DOGE/' + address, None): {'confirmed': '128338823749.97261401', 'unconfirmed': '-1.00000000'}})
        self.assertEqual(client.getbalance([address]), 12833882374897261401)

    def test_service_sochain_estimatefee(self):
        def projected(num_txs, median, min_possible):
            return {'num_txs': num_txs, 'median_fee_rate_precise': median,
                    'min_fee_rate_possible_precise': min_possible}

        mempool = {'loading': False, 'quote_targets': None,
                   'blocks': [projected(613, '3.14', '1.00')] + [projected(0, '0.00', '1.00')] * 5}
        client = self.sochain_client('litecoin', 'LTC', {('network_info/LTC', None): {'mempool': mempool}})
        self.assertEqual(client.estimatefee(1), 3140)
        # Empty projected block: the lowest fee rate that is accepted
        self.assertEqual(client.estimatefee(5), 1000)

        # Dogecoin: fee rates its mining pools accepted lately
        mempool = {'loading': False, 'blocks': [projected(9, '50852.97', '100.00')] + [projected(0, '0', '100')] * 5,
                   'quote_targets': {'fast': {'fee_rate': 100442, 'within_blocks': 1},
                                     'normal': {'fee_rate': 50000, 'within_blocks': 3},
                                     'slow': {'fee_rate': 2000, 'within_blocks': 6},
                                     'confidence': 0.95, 'samples': 200}}
        client = self.sochain_client('dogecoin', 'DOGE', {('network_info/DOGE', None): {'mempool': mempool}})
        self.assertEqual(client.estimatefee(1), 100442000)
        self.assertEqual(client.estimatefee(5), 50000000)
        self.assertEqual(client.estimatefee(25), 2000000)
