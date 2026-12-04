# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Unit Tests for PSBT (BIP174) class
#    © 2026 December - 1200 Web Development <http://1200wd.com/>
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

import json
import os
import unittest

from bitcoinlib.keys import HDKey, Signature, verify
from bitcoinlib.psbt import PSBT, PSBTError, PSBTInput, path_to_string, _input_scripts, PSBT_IN_PARTIAL_SIG
from bitcoinlib.transactions import Transaction, Input, Output

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))

with open(os.path.join(DATA_DIR, 'psbt_test_vectors.json')) as f:
    VECTORS = json.load(f)


class TestPSBTVectors(unittest.TestCase):
    """Bitcoin Core's PSBT test vectors (test/functional/data/rpc_psbt.json), version 0 without taproot fields"""

    def test_psbt_invalid(self):
        for psbt in VECTORS['invalid']:
            with self.subTest(psbt=psbt[:40]):
                self.assertRaises(PSBTError, PSBT.parse, psbt, network='testnet')

    def test_psbt_valid(self):
        for psbt in VECTORS['valid']:
            with self.subTest(psbt=psbt[:40]):
                parsed = PSBT.parse(psbt, network='testnet')
                self.assertEqual(PSBT.parse(parsed.as_base64(), network='testnet'), parsed)
                self.assertEqual(PSBT.parse(parsed.as_hex(), network='testnet'), parsed)

    def test_psbt_valid_serialization(self):
        # Bitcoin Core writes the unsigned transaction first; one vector has the version field before it
        exact = [psbt for psbt in VECTORS['valid'] if PSBT.parse(psbt, network='testnet').as_base64() == psbt]
        self.assertEqual(len(exact), len(VECTORS['valid']) - 1)

    def test_psbt_creator(self):
        v = VECTORS['creator'][0]
        inputs = [Input(i['txid'], i['vout'], network='regtest') for i in v['inputs']]
        outputs = [Output(int(round(list(o.values())[0] * 1e8)), list(o.keys())[0], network='regtest')
                   for o in v['outputs']]
        t = Transaction(inputs, outputs, version=2, network='regtest')
        self.assertEqual(t.as_psbt().as_base64(), v['result'])

    def test_psbt_signer(self):
        for n, v in enumerate(VECTORS['signer']):
            with self.subTest(n=n):
                psbt = PSBT.parse(v['psbt'], network='testnet')
                expected = PSBT.parse(v['result'], network='testnet')
                n_signatures = psbt.sign(v['privkeys'])
                if v['psbt'] == v['result']:
                    self.assertEqual(n_signatures, 0)
                    self.assertEqual(psbt.as_base64(), v['psbt'])
                    continue
                self.assertEqual(n_signatures, 2)
                for mine, theirs in zip(psbt.inputs, expected.inputs):
                    self.assertEqual(set(mine.pairs), set(theirs.pairs))
                    self.assertEqual({k: v for k, v in mine.pairs.items() if k[0] != PSBT_IN_PARTIAL_SIG},
                                     {k: v for k, v in theirs.pairs.items() if k[0] != PSBT_IN_PARTIAL_SIG})
                for index_n, psbt_input in enumerate(psbt.inputs):
                    spend = psbt._spend_info(index_n)
                    sighash = psbt._signature_hash(index_n, spend, psbt_input.sighash_type or 1)
                    for public_key, signature in psbt_input.partial_sigs.items():
                        self.assertTrue(verify(sighash, Signature.parse_bytes(signature, public_key)))

    def test_psbt_signer_same_signatures_as_bitcoin_core(self):
        # Bitcoin Core grinds for signatures with a low R value. Both signatures of the first signer vector have
        # one, so plain RFC6979 signatures are identical.
        v = VECTORS['signer'][0]
        psbt = PSBT.parse(v['psbt'], network='testnet')
        psbt.sign(v['privkeys'])
        self.assertEqual(psbt.as_base64(), v['result'])

    def test_psbt_combiner(self):
        for v in VECTORS['combiner']:
            psbts = [PSBT.parse(p, network='testnet') for p in v['combine']]
            self.assertEqual(psbts[0].combine(*psbts[1:]).as_base64(), v['result'])

    def test_psbt_finalizer(self):
        v = VECTORS['finalizer'][0]
        psbt = PSBT.parse(v['finalize'], network='testnet')
        self.assertTrue(psbt.finalize())
        self.assertEqual(psbt.as_base64(), v['result'])

    def test_psbt_extractor(self):
        v = VECTORS['extractor'][0]
        t = PSBT.parse(v['extract'], network='testnet').extract()
        self.assertEqual(t.raw_hex(), v['result'])
        self.assertEqual(Transaction.parse_psbt(v['extract'], network='testnet').raw_hex(), v['result'])


class TestPSBTRoundTrip(unittest.TestCase):
    """
    Sign transactions through PSBTs, one signer at a time, and compare the result with the same transaction signed
    by Transaction.sign()
    """

    keys = [HDKey(network='testnet') for _ in range(3)]
    to_address = HDKey(network='testnet').address()
    value = 100000

    def _transaction(self, script_type, witness_type, prev_txid='aa' * 32, multisig=False):
        if multisig:
            inp = Input(prev_txid, 1, keys=[k.public() for k in self.keys], script_type='p2sh_multisig',
                        sigs_required=2, witness_type=witness_type, value=self.value, network='testnet')
        else:
            inp = Input(prev_txid, 1, keys=self.keys[0].public(), script_type=script_type, witness_type=witness_type,
                        value=self.value, network='testnet')
        output = Output(self.value - 1000, address=self.to_address, network='testnet')
        return Transaction([inp], [output], witness_type='legacy' if witness_type == 'legacy' else 'segwit',
                           network='testnet')

    def _check_round_trip(self, script_type, witness_type, multisig=False):
        t = self._transaction(script_type, witness_type, multisig=multisig)
        prev_tx = None
        if witness_type == 'legacy':
            # Non-segwit inputs are only signed with the full previous transaction
            script_pubkey = _input_scripts(t.inputs[0])[0]
            prev_tx = Transaction([Input('bb' * 32, 0, network='testnet')],
                                  [Output(1, lock_script=b'\x51', network='testnet'),
                                   Output(self.value, lock_script=script_pubkey, network='testnet')],
                                  network='testnet')
            t = self._transaction(script_type, witness_type, prev_txid=prev_tx.txid, multisig=multisig)

        signer_keys = self.keys[:2] if multisig else self.keys[:1]
        psbts = []
        for key in signer_keys:
            psbt = t.as_psbt()
            if prev_tx:
                psbt.inputs[0].set_non_witness_utxo(prev_tx)
            psbt = PSBT.parse(psbt.as_base64(), network='testnet')
            self.assertEqual(psbt.sign(key), 1)
            self.assertEqual(psbt.sign(key), 0)
            psbts.append(psbt)
        combined = psbts[0].combine(*psbts[1:])
        self.assertFalse(combined.is_final)
        self.assertTrue(combined.finalize())
        signed = combined.extract()

        t.sign(signer_keys)
        self.assertTrue(t.verify())
        self.assertEqual(signed.raw_hex(), t.raw_hex())
        self.assertEqual(signed.txid, Transaction.parse_hex(t.raw_hex(), network='testnet').txid)

    def test_psbt_p2wpkh(self):
        self._check_round_trip('sig_pubkey', 'segwit')

    def test_psbt_p2sh_p2wpkh(self):
        self._check_round_trip('p2sh_p2wpkh', 'p2sh-segwit')

    def test_psbt_p2pkh(self):
        self._check_round_trip('sig_pubkey', 'legacy')

    def test_psbt_p2wsh_multisig(self):
        self._check_round_trip('p2sh_multisig', 'segwit', multisig=True)

    def test_psbt_p2sh_p2wsh_multisig(self):
        self._check_round_trip('p2sh_multisig', 'p2sh-segwit', multisig=True)

    def test_psbt_p2sh_multisig(self):
        self._check_round_trip('p2sh_multisig', 'legacy', multisig=True)

    def test_psbt_from_signed_transaction(self):
        t = self._transaction('sig_pubkey', 'segwit')
        t.sign(self.keys[0])
        psbt = t.as_psbt()
        self.assertTrue(psbt.is_final)
        self.assertEqual(psbt.extract().raw_hex(), t.raw_hex())
        self.assertEqual(Transaction.parse_psbt(psbt.as_base64(), network='testnet').txid, t.txid)

    def test_psbt_partially_signed_multisig_transaction(self):
        t = self._transaction('p2sh_multisig', 'segwit', multisig=True)
        t.sign(self.keys[0])
        psbt = t.as_psbt()
        self.assertFalse(psbt.is_final)
        self.assertEqual(list(psbt.inputs[0].partial_sigs), [self.keys[0].public_byte])
        self.assertEqual(psbt.sign(self.keys[2]), 1)
        self.assertTrue(psbt.finalize())
        t2 = self._transaction('p2sh_multisig', 'segwit', multisig=True)
        t2.sign([self.keys[0], self.keys[2]])
        self.assertEqual(psbt.extract().raw_hex(), t2.raw_hex())

    def test_psbt_sign_with_master_key(self):
        master = HDKey(network='testnet')
        path = "m/84'/1'/0'/0/5"
        child = master.key_for_path(path)
        inp = Input('cc' * 32, 0, keys=child.public(), witness_type='segwit', value=self.value, network='testnet')
        t = Transaction([inp], [Output(self.value - 500, address=child.address(), network='testnet')],
                        witness_type='segwit', network='testnet')
        psbt = t.as_psbt()
        psbt.inputs[0].add_bip32_derivation(child.public_byte, master.fingerprint,
                                            [84 + 0x80000000, 1 + 0x80000000, 0x80000000, 0, 5])
        self.assertEqual(path_to_string(list(psbt.inputs[0].bip32_derivations.values())[0][1]), path)
        self.assertEqual(psbt.sign(HDKey(network='testnet')), 0)
        self.assertEqual(psbt.sign(master), 1)
        self.assertTrue(psbt.finalize())
        t.sign(child)
        self.assertEqual(psbt.extract().raw_hex(), t.raw_hex())


class TestPSBTRules(unittest.TestCase):

    def setUp(self):
        self.psbt = PSBT.parse(VECTORS['signer'][0]['psbt'], network='testnet')
        self.keys = VECTORS['signer'][0]['privkeys']

    def test_psbt_sighash_type_mismatch_is_not_signed(self):
        self.assertEqual(self.psbt.sign(self.keys, hash_type=2), 0)

    def test_psbt_finalizer_needs_enough_signatures(self):
        self.psbt.sign(self.keys[0])
        self.assertFalse(self.psbt.finalize())
        self.assertRaises(PSBTError, self.psbt.extract)

    def test_psbt_combine_different_transactions(self):
        other = PSBT.parse(VECTORS['valid'][0], network='testnet')
        self.assertRaises(PSBTError, self.psbt.combine, other)

    def test_psbt_xpub(self):
        xpub = HDKey(network='testnet').public_master()
        self.psbt.add_xpub(xpub, b'\x01\x02\x03\x04', [0x80000000 + 48, 0x80000000 + 1, 0x80000000])
        parsed = PSBT.parse(self.psbt.as_base64(), network='testnet')
        ((key, (fingerprint, path)),) = parsed.xpubs.items()
        self.assertEqual(key.public_byte, xpub.public_byte)
        self.assertEqual(fingerprint, b'\x01\x02\x03\x04')
        self.assertEqual(path_to_string(path), "m/48'/1'/0'")

    def test_psbt_parse_errors(self):
        self.assertRaises(PSBTError, PSBT.parse, 'not a psbt')
        self.assertRaises(PSBTError, PSBT.parse, b'psbt\xff')
        self.assertRaises(PSBTError, PSBTInput({b'\x03': b'\x01'})._check)


if __name__ == '__main__':
    unittest.main()
