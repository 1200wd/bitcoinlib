import operator
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bitcoinlib.encoding import EncodingError, Quantity, addr_base58_to_pubkeyhash, change_base
from bitcoinlib.keys import BKeyError, HDKey, Key, bip38_create_new_encrypted_wif
from bitcoinlib.services.bcoin import BcoinClient
from bitcoinlib.tools import benchmark
from bitcoinlib.transactions import Input, Transaction, TransactionError
from bitcoinlib.wallets import WalletError, WalletKey, WalletTransaction


class AssertionValidationTests(unittest.TestCase):
    def test_base58_checksum_and_quantity_validation(self):
        address = '1BoatSLRHtKNngkdXEeobR76b53LETtpyT'
        self.assertTrue(addr_base58_to_pubkeyhash(address))
        invalid_address = address[:-1] + ('1' if address[-1] != '1' else '2')
        with self.assertRaisesRegex(EncodingError, 'checksum'):
            addr_base58_to_pubkeyhash(invalid_address)
        self.assertEqual(Quantity(-1).value, -1)

    def test_bip38_intermediate_checksum(self):
        invalid_intermediate = change_base(b'\xff' * 49 + b'\0' * 4, 256, 58)
        with self.assertRaisesRegex(BKeyError, 'checksum'):
            bip38_create_new_encrypted_wif(invalid_intermediate)

    def test_generated_key_option_and_key_arithmetic_operands(self):
        with self.assertRaisesRegex(BKeyError, 'private'):
            Key(is_private=False)

        private_key = Key(1)
        public_key = private_key.public()
        for operation in (operator.add, operator.sub, operator.mul):
            with self.subTest(operation=operation.__name__, operand='public self'):
                with self.assertRaises(BKeyError):
                    operation(public_key, private_key)
            with self.subTest(operation=operation.__name__, operand='public other'):
                with self.assertRaises(BKeyError):
                    operation(private_key, public_key)
            with self.subTest(operation=operation.__name__, operand='invalid type'):
                with self.assertRaises(TypeError):
                    operation(private_key, object())

    @staticmethod
    def wallet_key_row(public=None, private=None):
        return SimpleNamespace(
            public=public,
            private=private,
            name='',
            wallet_id=1,
            account_id=0,
            change=0,
            address_index=0,
            wif='',
            address='',
            balance=0,
            purpose=44,
            parent_id=None,
            is_private=bool(private),
            path='',
            network_name='bitcoin',
            depth=0,
            key_type='bip32',
            compressed=True,
            encoding='base58',
            cosigner_id=None,
            used=False,
            witness_type='legacy',
            wallet=SimpleNamespace(network_name='bitcoin', cosigner_id=None),
            multisig_children=[],
        )

    def test_wallet_key_mismatches_and_missing_stored_fields(self):
        key = HDKey(1)

        class FakeSession:
            def __init__(self, row):
                self.row = row

            def query(self, _model):
                return self

            def filter_by(self, **_kwargs):
                return self

            def first(self):
                return self.row

        for row in (
            self.wallet_key_row(public=b'wrong'),
            self.wallet_key_row(public=key.public_byte, private=b'wrong'),
        ):
            with self.subTest(row=row):
                with self.assertRaisesRegex(WalletError, 'does not match'):
                    WalletKey(1, FakeSession(row), key)

        wallet_key = WalletKey(1, FakeSession(self.wallet_key_row()), key)
        self.assertIs(wallet_key._hdkey_object, key)

    def test_wallet_transaction_requires_wallet(self):
        with self.assertRaisesRegex(WalletError, 'Wallet'):
            WalletTransaction(hdwallet=object())

    def test_wallet_transaction_requires_database_id(self):
        db_transaction = SimpleNamespace(
            id=0,
            block_height=0,
            confirmations=0,
            date=None,
            fee=0,
            status='',
            input_total=0,
            output_total=0,
            network_name='bitcoin',
            raw=None,
            verified=False,
            locktime=0,
        )

        class FakeQuery:
            def filter(self, *_conditions):
                return self

            def scalar(self):
                return db_transaction

        class FakeSession:
            def query(self, _model):
                return FakeQuery()

        wallet_transaction = WalletTransaction.__new__(WalletTransaction)
        wallet_transaction.hdwallet = SimpleNamespace(session=FakeSession(), wallet_id=1, _commit=Mock())
        wallet_transaction.txid = '00' * 32
        wallet_transaction.block_height = None
        wallet_transaction.size = 0
        wallet_transaction.confirmations = 0
        wallet_transaction.date = None
        wallet_transaction.fee = 0
        wallet_transaction.status = ''
        wallet_transaction.input_total = 0
        wallet_transaction.output_total = 0
        wallet_transaction.network = SimpleNamespace(name='bitcoin')
        wallet_transaction.rawtx = None
        wallet_transaction.verified = False
        wallet_transaction.account_id = 0
        wallet_transaction.locktime = 0
        wallet_transaction.version_int = 1
        wallet_transaction.coinbase = False
        wallet_transaction.index = 0
        wallet_transaction.inputs = []
        wallet_transaction.outputs = []

        with self.assertRaisesRegex(WalletError, 'transaction ID'):
            wallet_transaction.store()

    def test_segwit_signature_witness_validation(self):
        tx = Transaction(witness_type='legacy', inputs=[Input('00' * 32, 0, value=1)])
        with self.assertRaisesRegex(TransactionError, 'witness type'):
            tx.signature_segwit(0)

        segwit_tx = Transaction(
            witness_type='segwit', inputs=[Input('00' * 32, 0, value=1, redeemscript=b'\x51')]
        )
        self.assertIsInstance(segwit_tx.signature_segwit(0), bytes)
        self.assertIsInstance(segwit_tx.signature(0, witness_type='p2sh-segwit'), bytes)

    def test_bcoin_transaction_limit(self):
        client = BcoinClient.__new__(BcoinClient)
        with self.assertRaisesRegex(ValueError, 'positive'):
            client.gettransactions('address', limit=0)
        with self.assertRaisesRegex(ValueError, 'positive'):
            client.gettransactions('address', limit=-1)

    def test_benchmark_bip38_check(self):
        class FakeKey:
            def __init__(self, wif):
                self.value = wif

            def encrypt(self, password):
                return 'encrypted-key'

            def wif(self):
                return self.value

        with patch.object(benchmark, 'Key', side_effect=[FakeKey('first'), FakeKey('second')]):
            with self.assertRaisesRegex(ValueError, 'BIP38.*round-trip'):
                benchmark.Benchmark.benchmark_bip38()

    def test_benchmark_base_conversion_check(self):
        with patch.object(benchmark.random, 'randint', return_value=42), \
                patch.object(benchmark, 'change_base', side_effect=['base58', 'base32', 43]):
            with self.assertRaisesRegex(ValueError, 'Base58 round-trip'):
                benchmark.Benchmark.benchmark_encoding()

    def test_benchmark_transaction_check(self):
        class FakeTransaction:
            def __init__(self):
                self.inputs = [SimpleNamespace(value=None)]
                self.verified = False

            def verify(self):
                self.verified = False

        fake_transaction = FakeTransaction()
        fake_transaction_class = SimpleNamespace(parse=lambda _raw: fake_transaction)
        with patch.object(benchmark, 'BITCOINLIB_VERSION', '1.0'), \
                patch.object(benchmark, 'Transaction', fake_transaction_class):
            with self.assertRaisesRegex(ValueError, 'Transaction verification failed'):
                benchmark.Benchmark.benchmark_transactions()

    def test_benchmark_multisig_check(self):
        class FakeKey:
            def __init__(self, **_kwargs):
                pass

            def public_master(self, multisig):
                return self

            def address(self):
                return 'destination'

        class FakeTransaction:
            def __init__(self):
                self.inputs = [SimpleNamespace(signatures=[])]

            def sign(self, _key):
                self.inputs[0].signatures.append(b'signature')

            def verify(self):
                return False

        fake_transaction = FakeTransaction()
        fake_wallet = Mock()
        fake_wallet.sweep.return_value = fake_transaction
        fake_wallet_method = SimpleNamespace(create=Mock(return_value=fake_wallet))
        with patch.object(benchmark, 'HDKey', FakeKey), \
                patch.object(benchmark, 'wallet_method', fake_wallet_method), \
                patch.object(benchmark.random, 'randint', return_value=7), \
                patch.object(benchmark.random, 'choice', side_effect=lambda values: values[0]):
            with self.assertRaisesRegex(ValueError, 'Multisig transaction verification failed'):
                benchmark.Benchmark.benchmark_wallets_multisig()


if __name__ == '__main__':
    unittest.main()
