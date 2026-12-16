import hashlib
import unittest
from unittest.mock import Mock, patch

from bitcoinlib.encoding import EncodingError, pubkeyhash_to_addr_bech32
from bitcoinlib.services.electrumx import ElectrumxClient


def electrumx_scripthash(script):
    return hashlib.sha256(script).digest()[::-1].hex()


class TestElectrumxScriptHash(unittest.TestCase):
    TAPROOT_ADDRESS = 'bc1p5d7rjq7g6rdk2yhzks9smlaqtedr4dekq08ge8ztwac72sfr9rusxg3297'
    TAPROOT_SCRIPT = bytes.fromhex(
        '5120a37c3903c8d0db6512e2b40b0dffa05e5a3ab73603ce8c9c4b7771e5412328f9'
    )

    def setUp(self):
        self.client = ElectrumxClient('bitcoin', 'localhost:50001', 100000000, '')

    def test_legacy_and_nested_segwit_scripts(self):
        vectors = [
            (
                '1BoatSLRHtKNngkdXEeobR76b53LETtpyT',
                '76a9147680adec8eabcabac676be9e83854ade0bd22cdb88ac',
            ),
            (
                '3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy',
                'a914b472a266d0bd89c13706a4132ccfb16f7c3b9fcb87',
            ),
            (
                '3Disr2CmERuYuuMkkfGrjRUHqDENQvtNep',
                'a91483fb99225346f4d07f27efae8ca7bef3d31e9cb987',
            ),
        ]
        for address, locking_script in vectors:
            with self.subTest(address=address):
                self.assertEqual(self.client._get_scripthash(address),
                                 electrumx_scripthash(bytes.fromhex(locking_script)))

    def test_witness_v0_scripts(self):
        for program in (bytes(range(20)), bytes(range(32))):
            address = pubkeyhash_to_addr_bech32(program, prefix='bc', witver=0)
            locking_script = b'\x00' + bytes([len(program)]) + program
            with self.subTest(program_length=len(program)):
                self.assertEqual(self.client._get_scripthash(address), electrumx_scripthash(locking_script))

    def test_bip350_taproot_vector(self):
        self.assertEqual(self.client._get_scripthash(self.TAPROOT_ADDRESS),
                         electrumx_scripthash(self.TAPROOT_SCRIPT))

    def test_future_witness_versions_and_program_lengths(self):
        for witness_version in range(1, 17):
            for program_length in (2, 20, 32, 40):
                program = bytes((witness_version + i) % 256 for i in range(program_length))
                locking_script = bytes([0x50 + witness_version, program_length]) + program
                if program_length in (20, 32, 40):
                    address = pubkeyhash_to_addr_bech32(program, prefix='bc', witver=witness_version)
                else:
                    address = pubkeyhash_to_addr_bech32(locking_script, prefix='bc')
                with self.subTest(witness_version=witness_version, program_length=program_length):
                    self.assertEqual(self.client._get_scripthash(address), electrumx_scripthash(locking_script))

    def test_invalid_address_is_rejected(self):
        with self.assertRaises(EncodingError):
            self.client._get_scripthash('not a bitcoin address')

    @patch('bitcoinlib.services.electrumx.deserialize_address')
    def test_unknown_legacy_script_type_is_rejected(self, deserialize_address):
        deserialize_address.return_value = {'encoding': 'base58', 'script_type': 'unknown'}
        with self.assertRaisesRegex(ValueError, 'Unsupported address script type'):
            self.client._get_scripthash('address')

    def test_balance_utxos_and_history_use_the_script_hash(self):
        expected = electrumx_scripthash(self.TAPROOT_SCRIPT)

        self.client.compose_request = Mock(return_value={'confirmed': 100, 'unconfirmed': -5})
        self.assertEqual(self.client.getbalance([self.TAPROOT_ADDRESS]), 95)
        self.client.compose_request.assert_called_once_with('blockchain.scripthash.get_balance', [expected])

        self.client.latest_block = 100
        self.client.compose_request = Mock(return_value=[])
        self.assertEqual(self.client.getutxos(self.TAPROOT_ADDRESS), [])
        self.client.compose_request.assert_called_once_with('blockchain.scripthash.listunspent', [expected])

        self.client.compose_request = Mock(return_value=[])
        self.assertEqual(self.client.gettransactions(self.TAPROOT_ADDRESS), [])
        self.client.compose_request.assert_called_once_with('blockchain.scripthash.get_history', [expected])
