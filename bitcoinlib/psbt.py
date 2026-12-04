# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    PSBT class for Partially Signed Bitcoin Transactions (BIP174)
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

"""
Partially Signed Bitcoin Transactions (PSBT), version 0, as specified in BIP174.

A PSBT holds an unsigned transaction plus everything a signer needs to sign it: the outputs being spent, the redeem
and witness scripts and the BIP32 origins of the keys. Different parties fill it in and pass it on, which is how
offline and multisig signing work between wallets such as Bitcoin Core, Sparrow, Specter and hardware wallets.

The roles from BIP174 are methods of the :class:`PSBT` class: :func:`PSBT.from_transaction` (creator and updater),
:func:`PSBT.sign` (signer), :func:`PSBT.combine` (combiner), :func:`PSBT.finalize` (finalizer) and
:func:`PSBT.extract` (transaction extractor).

Supported input scripts are P2PKH, P2WPKH, P2SH-P2WPKH and multisig in P2SH, P2WSH and P2SH-P2WSH. Fields this module
does not use, such as taproot (BIP371) and proprietary fields, are kept and written back unchanged.
"""

import base64
import binascii
import logging
from io import BytesIO

from bitcoinlib.config.config import SIGHASH_ALL, SIGHASH_NONE, SIGHASH_SINGLE, SIGHASH_ANYONECANPAY, \
    DEFAULT_NETWORK
from bitcoinlib.encoding import int_to_varbyteint, read_varbyteint, hash160, sha256, double_sha256, ripemd160, \
    base58encode, change_base
from bitcoinlib.keys import HDKey, Key, Signature, sign
from bitcoinlib.scripts import Script, data_pack
from bitcoinlib.transactions import Transaction

_logger = logging.getLogger(__name__)

PSBT_MAGIC = b'psbt\xff'

PSBT_GLOBAL_UNSIGNED_TX = 0x00
PSBT_GLOBAL_XPUB = 0x01
PSBT_GLOBAL_VERSION = 0xfb
PSBT_GLOBAL_PROPRIETARY = 0xfc
# Version 2 (BIP370) global fields, not allowed in a version 0 PSBT
PSBT_GLOBAL_V2_FIELDS = range(0x02, 0x07)

PSBT_IN_NON_WITNESS_UTXO = 0x00
PSBT_IN_WITNESS_UTXO = 0x01
PSBT_IN_PARTIAL_SIG = 0x02
PSBT_IN_SIGHASH_TYPE = 0x03
PSBT_IN_REDEEM_SCRIPT = 0x04
PSBT_IN_WITNESS_SCRIPT = 0x05
PSBT_IN_BIP32_DERIVATION = 0x06
PSBT_IN_FINAL_SCRIPTSIG = 0x07
PSBT_IN_FINAL_SCRIPTWITNESS = 0x08
PSBT_IN_POR_COMMITMENT = 0x09
PSBT_IN_RIPEMD160 = 0x0a
PSBT_IN_SHA256 = 0x0b
PSBT_IN_HASH160 = 0x0c
PSBT_IN_HASH256 = 0x0d
# Version 2 (BIP370) input fields, not allowed in a version 0 PSBT
PSBT_IN_V2_FIELDS = range(0x0e, 0x13)

PSBT_OUT_REDEEM_SCRIPT = 0x00
PSBT_OUT_WITNESS_SCRIPT = 0x01
PSBT_OUT_BIP32_DERIVATION = 0x02
# Version 2 (BIP370) output fields, not allowed in a version 0 PSBT
PSBT_OUT_V2_FIELDS = range(0x03, 0x05)

# Hash preimage fields: key data is the hash of the value
_PREIMAGE_HASHES = {
    PSBT_IN_RIPEMD160: ripemd160,
    PSBT_IN_SHA256: sha256,
    PSBT_IN_HASH160: hash160,
    PSBT_IN_HASH256: double_sha256,
}

HARDENED = 0x80000000


class PSBTError(Exception):
    """
    Handle PSBT class Exceptions
    """

    def __init__(self, msg=''):
        self.msg = msg
        _logger.error(msg)

    def __str__(self):
        return self.msg


def _ser_string(data):
    """Length-prefixed byte string, also for empty strings (unlike encoding.varstr)"""
    return int_to_varbyteint(len(data)) + data


def _read_string(stream):
    position = stream.tell()
    if not stream.read(1):
        raise PSBTError("Unexpected end of data")
    stream.seek(position)
    length = read_varbyteint(stream)
    data = stream.read(length)
    if len(data) != length:
        raise PSBTError("Unexpected end of data")
    return data


def _key_type(key):
    """Key type and key data of a PSBT key. The key type is a compact size integer"""
    stream = BytesIO(key)
    key_type = read_varbyteint(stream)
    return key_type, stream.read()


def _check_pubkey(key_data):
    if len(key_data) not in (33, 65):
        raise PSBTError("Public key in PSBT key has an invalid length")
    try:
        Key(key_data)
    except Exception:
        raise PSBTError("Invalid public key in PSBT key")


def _parse_key_origin(value):
    """Master key fingerprint and derivation path of a BIP32 derivation or global xpub value"""
    if len(value) < 4 or len(value) % 4:
        raise PSBTError("Invalid BIP32 key origin")
    path = [int.from_bytes(value[i:i + 4], 'little') for i in range(4, len(value), 4)]
    return value[:4], path


def _ser_key_origin(fingerprint, path):
    return fingerprint + b''.join(index.to_bytes(4, 'little') for index in path)


def path_to_string(path):
    """
    Convert a list of BIP32 child indexes to a path string such as "m/48'/1'/0'/2'/0/0"

    :param path: Child indexes, hardened ones with the 0x80000000 bit set
    :type path: list of int

    :return str:
    """
    return '/'.join(['m'] + ["%d'" % (i - HARDENED) if i >= HARDENED else str(i) for i in path])


def _parse_witness_stack(data):
    stream = BytesIO(data)
    items = [_read_string(stream) for _ in range(read_varbyteint(stream))]
    if stream.read():
        raise PSBTError("Final script witness has trailing data")
    return items


def _ser_witness_stack(items):
    return int_to_varbyteint(len(items)) + b''.join(_ser_string(item) for item in items)


def _parse_tx_output(data):
    """Value and locking script of a serialized transaction output, as in PSBT_IN_WITNESS_UTXO"""
    stream = BytesIO(data)
    value_bytes = stream.read(8)
    if len(value_bytes) != 8:
        raise PSBTError("Invalid witness UTXO")
    script = _read_string(stream)
    if stream.read():
        raise PSBTError("Witness UTXO has trailing data")
    return int.from_bytes(value_bytes, 'little'), script


class _UnsignedTx(object):
    """
    The unsigned transaction of a PSBT in its network serialization without witnesses. Kept separately from
    :class:`Transaction` so it is written back byte for byte.
    """

    def __init__(self, raw):
        stream = BytesIO(raw)
        try:
            self.version = stream.read(4)
            self.inputs = []
            for _ in range(read_varbyteint(stream)):
                prev_txid = stream.read(32)[::-1]
                output_n = int.from_bytes(stream.read(4), 'little')
                script_sig = _read_string(stream)
                sequence = int.from_bytes(stream.read(4), 'little')
                self.inputs.append((prev_txid, output_n, script_sig, sequence))
            self.outputs = []
            for _ in range(read_varbyteint(stream)):
                value = int.from_bytes(stream.read(8), 'little')
                self.outputs.append((value, _read_string(stream)))
            locktime = stream.read(4)
        except Exception:
            raise PSBTError("Invalid unsigned transaction")
        if len(locktime) != 4 or stream.read():
            raise PSBTError("Invalid unsigned transaction")
        if any(script_sig for _, _, script_sig, _ in self.inputs):
            raise PSBTError("Unsigned transaction must have empty scriptSigs")
        self.locktime = int.from_bytes(locktime, 'little')
        self.raw = raw

    def serialize(self, script_sigs=None, witnesses=None):
        """Serialize, with the given scriptSigs and witness stacks if any"""
        script_sigs = script_sigs or [b''] * len(self.inputs)
        has_witness = witnesses and any(witnesses)
        r = self.version
        if has_witness:
            r += b'\x00\x01'
        r += int_to_varbyteint(len(self.inputs))
        for (prev_txid, output_n, _, sequence), script_sig in zip(self.inputs, script_sigs):
            r += prev_txid[::-1] + output_n.to_bytes(4, 'little') + _ser_string(script_sig) + \
                sequence.to_bytes(4, 'little')
        r += int_to_varbyteint(len(self.outputs))
        for value, script in self.outputs:
            r += value.to_bytes(8, 'little') + _ser_string(script)
        if has_witness:
            r += b''.join(_ser_witness_stack(w or []) for w in witnesses)
        return r + self.locktime.to_bytes(4, 'little')


class _PSBTMap(object):
    """A map of key-value pairs: the global map, or the map of an input or output"""

    def __init__(self, pairs=None):
        self.pairs = dict(pairs or {})

    def _get(self, key_type, key_data=b''):
        return self.pairs.get(int_to_varbyteint(key_type) + key_data)

    def _set(self, key_type, value, key_data=b''):
        key = int_to_varbyteint(key_type) + key_data
        if value is None:
            self.pairs.pop(key, None)
        else:
            self.pairs[key] = value

    def _items(self, key_type):
        """Key data and value of every pair of the given key type"""
        return [(_key_type(k)[1], v) for k, v in self.pairs.items() if _key_type(k)[0] == key_type]

    def _sort_key(self, key):
        return key

    def serialize(self):
        # Fields are written in key type order, and within a key type in the order Bitcoin Core uses
        return b''.join(_ser_string(k) + _ser_string(self.pairs[k]) for k in sorted(self.pairs, key=self._sort_key)) \
            + b'\x00'

    @staticmethod
    def _read_pairs(stream):
        pairs = {}
        while True:
            key = _read_string(stream)
            if not key:
                return pairs
            if key in pairs:
                raise PSBTError("Duplicate key in PSBT: %s" % key.hex())
            pairs[key] = _read_string(stream)


class PSBTInput(_PSBTMap):
    """
    Input map of a PSBT: information needed to sign and finalize one input of the unsigned transaction
    """

    def _sort_key(self, key):
        # Bitcoin Core orders partial signatures by the hash160 of their public key
        key_type, key_data = _key_type(key)
        if key_type == PSBT_IN_PARTIAL_SIG:
            return key[:1] + hash160(key_data)
        return key

    def _check(self):
        for key, value in self.pairs.items():
            key_type, key_data = _key_type(key)
            if key_type in PSBT_IN_V2_FIELDS:
                raise PSBTError("PSBT version 2 field %d in a version 0 PSBT input" % key_type)
            if key_type in (PSBT_IN_NON_WITNESS_UTXO, PSBT_IN_WITNESS_UTXO, PSBT_IN_SIGHASH_TYPE,
                            PSBT_IN_REDEEM_SCRIPT, PSBT_IN_WITNESS_SCRIPT, PSBT_IN_FINAL_SCRIPTSIG,
                            PSBT_IN_FINAL_SCRIPTWITNESS, PSBT_IN_POR_COMMITMENT) and key_data:
                raise PSBTError("Input key type %d must not have key data" % key_type)
            if key_type in (PSBT_IN_PARTIAL_SIG, PSBT_IN_BIP32_DERIVATION):
                _check_pubkey(key_data)
            if key_type == PSBT_IN_NON_WITNESS_UTXO:
                try:
                    Transaction.parse_bytes(value, strict=False)
                except Exception:
                    raise PSBTError("Invalid non-witness UTXO")
            elif key_type == PSBT_IN_WITNESS_UTXO:
                _parse_tx_output(value)
            elif key_type == PSBT_IN_PARTIAL_SIG:
                try:
                    Signature.parse_bytes(value)
                except Exception:
                    raise PSBTError("Invalid partial signature")
            elif key_type == PSBT_IN_SIGHASH_TYPE and len(value) != 4:
                raise PSBTError("Sighash type must be 4 bytes")
            elif key_type == PSBT_IN_BIP32_DERIVATION:
                _parse_key_origin(value)
            elif key_type == PSBT_IN_FINAL_SCRIPTWITNESS:
                _parse_witness_stack(value)
            elif key_type in _PREIMAGE_HASHES:
                hash_len = 20 if key_type in (PSBT_IN_RIPEMD160, PSBT_IN_HASH160) else 32
                if len(key_data) != hash_len:
                    raise PSBTError("Hash preimage key has an invalid length")
                if _PREIMAGE_HASHES[key_type](value) != key_data:
                    raise PSBTError("Hash preimage does not match its hash")

    @property
    def non_witness_utxo(self):
        """Full previous transaction, as :class:`Transaction`, or None"""
        value = self._get(PSBT_IN_NON_WITNESS_UTXO)
        return None if value is None else Transaction.parse_bytes(value, strict=False)

    def set_non_witness_utxo(self, prev_tx):
        """
        Add the full previous transaction of the input, needed to sign non-segwit inputs

        :param prev_tx: Previous transaction as :class:`Transaction` or serialized
        :type prev_tx: Transaction, bytes
        """
        raw = prev_tx.raw() if isinstance(prev_tx, Transaction) else prev_tx
        self._set(PSBT_IN_NON_WITNESS_UTXO, raw)

    @property
    def witness_utxo(self):
        """Value and locking script of the output being spent, or None"""
        value = self._get(PSBT_IN_WITNESS_UTXO)
        return None if value is None else _parse_tx_output(value)

    @property
    def partial_sigs(self):
        """Signatures as dictionary of public key: DER signature with sighash type byte"""
        return dict(self._items(PSBT_IN_PARTIAL_SIG))

    def add_partial_sig(self, public_key, signature):
        self._set(PSBT_IN_PARTIAL_SIG, signature, public_key)

    @property
    def sighash_type(self):
        value = self._get(PSBT_IN_SIGHASH_TYPE)
        return None if value is None else int.from_bytes(value, 'little')

    @sighash_type.setter
    def sighash_type(self, value):
        self._set(PSBT_IN_SIGHASH_TYPE, None if value is None else value.to_bytes(4, 'little'))

    @property
    def redeem_script(self):
        return self._get(PSBT_IN_REDEEM_SCRIPT)

    @redeem_script.setter
    def redeem_script(self, value):
        self._set(PSBT_IN_REDEEM_SCRIPT, value)

    @property
    def witness_script(self):
        return self._get(PSBT_IN_WITNESS_SCRIPT)

    @witness_script.setter
    def witness_script(self, value):
        self._set(PSBT_IN_WITNESS_SCRIPT, value)

    @property
    def bip32_derivations(self):
        """BIP32 origins as dictionary of public key: (master key fingerprint, list of child indexes)"""
        return {pubkey: _parse_key_origin(value) for pubkey, value in self._items(PSBT_IN_BIP32_DERIVATION)}

    def add_bip32_derivation(self, public_key, fingerprint, path):
        self._set(PSBT_IN_BIP32_DERIVATION, _ser_key_origin(fingerprint, path), public_key)

    @property
    def final_script_sig(self):
        return self._get(PSBT_IN_FINAL_SCRIPTSIG)

    @property
    def final_script_witness(self):
        """Final witness stack as list of byte strings, or None"""
        value = self._get(PSBT_IN_FINAL_SCRIPTWITNESS)
        return None if value is None else _parse_witness_stack(value)

    @property
    def is_final(self):
        return self.final_script_sig is not None or self.final_script_witness is not None


class PSBTOutput(_PSBTMap):
    """
    Output map of a PSBT: scripts and key origins of an output, so signers can recognize their change
    """

    def _check(self):
        for key, value in self.pairs.items():
            key_type, key_data = _key_type(key)
            if key_type in PSBT_OUT_V2_FIELDS:
                raise PSBTError("PSBT version 2 field %d in a version 0 PSBT output" % key_type)
            if key_type in (PSBT_OUT_REDEEM_SCRIPT, PSBT_OUT_WITNESS_SCRIPT) and key_data:
                raise PSBTError("Output key type %d must not have key data" % key_type)
            if key_type == PSBT_OUT_BIP32_DERIVATION:
                _check_pubkey(key_data)
                _parse_key_origin(value)

    @property
    def redeem_script(self):
        return self._get(PSBT_OUT_REDEEM_SCRIPT)

    @redeem_script.setter
    def redeem_script(self, value):
        self._set(PSBT_OUT_REDEEM_SCRIPT, value)

    @property
    def witness_script(self):
        return self._get(PSBT_OUT_WITNESS_SCRIPT)

    @witness_script.setter
    def witness_script(self, value):
        self._set(PSBT_OUT_WITNESS_SCRIPT, value)

    @property
    def bip32_derivations(self):
        """BIP32 origins as dictionary of public key: (master key fingerprint, list of child indexes)"""
        return {pubkey: _parse_key_origin(value) for pubkey, value in self._items(PSBT_OUT_BIP32_DERIVATION)}

    def add_bip32_derivation(self, public_key, fingerprint, path):
        self._set(PSBT_OUT_BIP32_DERIVATION, _ser_key_origin(fingerprint, path), public_key)


class _SpendInfo(object):
    """
    What is needed to sign or finalize an input: the type of the output being spent, the script code for the
    signature hash, whether it is a segwit input, its value and the public keys that can sign it.
    """

    def __init__(self, script_type, script_code, segwit, value, public_keys=None, sigs_required=1, public_hash=None,
                 redeem_script=None, witness_script=None):
        self.script_type = script_type
        self.script_code = script_code
        self.segwit = segwit
        self.value = value
        self.public_keys = public_keys or []
        self.sigs_required = sigs_required
        self.public_hash = public_hash
        self.redeem_script = redeem_script
        self.witness_script = witness_script


def _p2pkh_script(public_hash):
    return b'\x76\xa9\x14' + public_hash + b'\x88\xac'


def _p2wpkh_script(public_hash):
    return b'\x00\x14' + public_hash


def _p2sh_script(redeem_script):
    return b'\xa9\x14' + hash160(redeem_script) + b'\x87'


def _p2wsh_script(witness_script):
    return b'\x00\x20' + sha256(witness_script)


def _multisig_keys(script):
    """Public keys and number of required signatures of a bare multisig script, or None"""
    try:
        s = Script.parse_bytes(script)
    except Exception:
        return None
    if s.script_types != ['multisig']:
        return None
    return [k.public_byte for k in s.keys], s.sigs_required


class PSBT(object):
    """
    Partially Signed Bitcoin Transaction (BIP174, version 0)

    Parse a PSBT made by another wallet, sign it and finalize it, or create one from a :class:`Transaction`
    with :func:`PSBT.from_transaction` or :func:`Transaction.as_psbt`.
    """

    def __init__(self, unsigned_tx, inputs=None, outputs=None, global_pairs=None, network=DEFAULT_NETWORK):
        """
        Create a PSBT from an unsigned transaction. Use :func:`PSBT.parse` to parse an existing PSBT or
        :func:`PSBT.from_transaction` to create one from a :class:`Transaction`.

        :param unsigned_tx: Unsigned transaction in network serialization without witnesses
        :type unsigned_tx: bytes
        :param inputs: One map per transaction input. Empty maps are created if not given
        :type inputs: list of PSBTInput
        :param outputs: One map per transaction output. Empty maps are created if not given
        :type outputs: list of PSBTOutput
        :param global_pairs: Global key-value pairs other than the unsigned transaction
        :type global_pairs: dict
        :param network: Network of the transaction, used to create :class:`Transaction` objects
        :type network: str, Network
        """
        self.tx = _UnsignedTx(unsigned_tx)
        self.inputs = inputs if inputs is not None else [PSBTInput() for _ in self.tx.inputs]
        self.outputs = outputs if outputs is not None else [PSBTOutput() for _ in self.tx.outputs]
        self.global_map = _PSBTMap(global_pairs)
        self.network = network
        self._check()

    def _check(self):
        if len(self.inputs) != len(self.tx.inputs):
            raise PSBTError("Number of PSBT inputs does not match the unsigned transaction")
        if len(self.outputs) != len(self.tx.outputs):
            raise PSBTError("Number of PSBT outputs does not match the unsigned transaction")
        for key, value in self.global_map.pairs.items():
            key_type, key_data = _key_type(key)
            if key_type == PSBT_GLOBAL_UNSIGNED_TX:
                raise PSBTError("Unsigned transaction must not be a global pair")
            if key_type in PSBT_GLOBAL_V2_FIELDS:
                raise PSBTError("PSBT version 2 global field %d in a version 0 PSBT" % key_type)
            if key_type == PSBT_GLOBAL_XPUB:
                if len(key_data) != 78:
                    raise PSBTError("Global xpub key must be 78 bytes")
                _parse_key_origin(value)
            elif key_type == PSBT_GLOBAL_VERSION:
                if key_data or len(value) != 4:
                    raise PSBTError("Invalid PSBT version field")
                if int.from_bytes(value, 'little') != 0:
                    raise PSBTError("Only PSBT version 0 is supported")
        for psbt_input, (prev_txid, output_n, _, _) in zip(self.inputs, self.tx.inputs):
            psbt_input._check()
            prev_tx = psbt_input.non_witness_utxo
            if prev_tx is not None:
                if bytes.fromhex(prev_tx.txid) != prev_txid:
                    raise PSBTError("Non-witness UTXO does not match the outpoint of input")
                if output_n >= len(prev_tx.outputs):
                    raise PSBTError("Non-witness UTXO does not have the output spent by input")
        for psbt_output in self.outputs:
            psbt_output._check()

    @classmethod
    def parse(cls, data, network=DEFAULT_NETWORK):
        """
        Parse a PSBT in base64, as hexadecimal string or as bytes

        :param data: Serialized PSBT
        :type data: str, bytes
        :param network: Network of the transaction
        :type network: str, Network

        :return PSBT:
        """
        if isinstance(data, str):
            data = data.strip()
            try:
                raw = bytes.fromhex(data)
            except ValueError:
                try:
                    raw = base64.b64decode(data, validate=True)
                except (binascii.Error, ValueError):
                    raise PSBTError("PSBT is neither base64 nor hexadecimal")
        else:
            raw = bytes(data)
        return cls.parse_bytes(raw, network=network)

    @classmethod
    def parse_bytes(cls, raw, network=DEFAULT_NETWORK):
        """
        Parse a PSBT in binary format

        :param raw: Serialized PSBT
        :type raw: bytes
        :param network: Network of the transaction
        :type network: str, Network

        :return PSBT:
        """
        if not raw.startswith(PSBT_MAGIC):
            raise PSBTError("Data does not start with the PSBT magic bytes")
        stream = BytesIO(raw[len(PSBT_MAGIC):])
        global_pairs = _PSBTMap._read_pairs(stream)
        unsigned_tx = global_pairs.pop(int_to_varbyteint(PSBT_GLOBAL_UNSIGNED_TX), None)
        if unsigned_tx is None:
            raise PSBTError("PSBT has no unsigned transaction")
        tx = _UnsignedTx(unsigned_tx)
        inputs = [PSBTInput(_PSBTMap._read_pairs(stream)) for _ in tx.inputs]
        outputs = [PSBTOutput(_PSBTMap._read_pairs(stream)) for _ in tx.outputs]
        if stream.read():
            raise PSBTError("PSBT has trailing data")
        return cls(unsigned_tx, inputs, outputs, global_pairs, network=network)

    def as_bytes(self):
        """
        Serialize PSBT in binary format

        :return bytes:
        """
        global_map = _PSBTMap(self.global_map.pairs)
        global_map.pairs[int_to_varbyteint(PSBT_GLOBAL_UNSIGNED_TX)] = self.tx.raw
        return PSBT_MAGIC + global_map.serialize() + b''.join(m.serialize() for m in self.inputs + self.outputs)

    def as_base64(self):
        """
        Serialize PSBT as base64 string, the usual text format of PSBTs

        :return str:
        """
        return base64.b64encode(self.as_bytes()).decode()

    def as_hex(self):
        """
        Serialize PSBT as hexadecimal string

        :return str:
        """
        return self.as_bytes().hex()

    def __repr__(self):
        return "<PSBT(inputs=%d, outputs=%d, final=%s)>" % (len(self.inputs), len(self.outputs), self.is_final)

    def __eq__(self, other):
        return isinstance(other, PSBT) and self.as_bytes() == other.as_bytes()

    @property
    def xpubs(self):
        """
        Extended public keys in the global map, as dictionary of :class:`HDKey`: (master key fingerprint, list of
        child indexes)

        :return dict:
        """
        xpubs = {}
        for key_data, value in self.global_map._items(PSBT_GLOBAL_XPUB):
            wif = base58encode(key_data + double_sha256(key_data)[:4])
            xpubs[HDKey(wif, network=self.network)] = _parse_key_origin(value)
        return xpubs

    def add_xpub(self, xpub, fingerprint, path):
        """
        Add an extended public key with its origin to the global map

        :param xpub: Extended public key
        :type xpub: HDKey, str
        :param fingerprint: Master key fingerprint
        :type fingerprint: bytes
        :param path: Child indexes from the master key, hardened ones with the 0x80000000 bit set
        :type path: list of int
        """
        if not isinstance(xpub, HDKey):
            xpub = HDKey(xpub, network=self.network)
        # BIP32 serialization with the xpub / tpub version bytes, without the base58 checksum
        raw = change_base(xpub.wif_public(witness_type='legacy', multisig=False), 58, 256)[:-4]
        self.global_map._set(PSBT_GLOBAL_XPUB, _ser_key_origin(fingerprint, path), raw)

    @property
    def is_final(self):
        """
        True if every input has its final scriptSig or witness and the transaction can be extracted

        :return bool:
        """
        return all(i.is_final for i in self.inputs)

    @property
    def transaction(self):
        """
        Unsigned transaction as :class:`Transaction` object, with the input values filled in where the PSBT knows
        them. Use :func:`extract` to get the signed transaction.

        :return Transaction:
        """
        t = Transaction.parse_bytes(self.tx.raw, strict=False, network=self.network)
        for n, psbt_input in enumerate(self.inputs):
            utxo = self._utxo(n)
            if utxo:
                t.inputs[n].value = utxo[0]
        return t

    def _utxo(self, index_n):
        """Value and locking script of the output spent by an input, or None if the PSBT does not include it"""
        psbt_input = self.inputs[index_n]
        prev_tx = psbt_input.non_witness_utxo
        if prev_tx is not None:
            output = prev_tx.outputs[self.tx.inputs[index_n][1]]
            return output.value, output.lock_script
        return psbt_input.witness_utxo

    def _spend_info(self, index_n):
        """
        Determine how an input is spent from its UTXO and scripts. Return None if the PSBT lacks the data or the
        scripts do not match, in which case the input can not be signed.
        """
        psbt_input = self.inputs[index_n]
        utxo = self._utxo(index_n)
        if utxo is None:
            return None
        value, script = utxo
        has_non_witness_utxo = psbt_input.non_witness_utxo is not None
        redeem_script = None
        if script[:2] == b'\xa9\x14' and script[-1:] == b'\x87' and len(script) == 23:
            redeem_script = psbt_input.redeem_script
            if redeem_script is None or _p2sh_script(redeem_script) != script:
                _logger.info("Input %d: redeem script missing or does not match the UTXO" % index_n)
                return None
            script = redeem_script

        if len(script) == 22 and script[:2] == b'\x00\x14':
            public_hash = script[2:]
            return _SpendInfo('p2wpkh', _p2pkh_script(public_hash), True, value, public_hash=public_hash,
                              redeem_script=redeem_script)
        if len(script) == 34 and script[:2] == b'\x00\x20':
            witness_script = psbt_input.witness_script
            if witness_script is None or _p2wsh_script(witness_script) != script:
                _logger.info("Input %d: witness script missing or does not match the UTXO" % index_n)
                return None
            multisig = _multisig_keys(witness_script)
            if multisig is None:
                _logger.info("Input %d: only multisig witness scripts are supported" % index_n)
                return None
            return _SpendInfo('p2wsh_multisig', witness_script, True, value, multisig[0], multisig[1],
                              redeem_script=redeem_script, witness_script=witness_script)

        # Not a segwit output: a non-witness signature needs the full previous transaction (BIP174 signer rule)
        if not has_non_witness_utxo:
            _logger.info("Input %d: non-witness input without non-witness UTXO" % index_n)
            return None
        if len(script) == 25 and script[:3] == b'\x76\xa9\x14' and script[-2:] == b'\x88\xac':
            return _SpendInfo('p2pkh', script, False, value, public_hash=script[3:23])
        if redeem_script is not None:
            multisig = _multisig_keys(redeem_script)
            if multisig is not None:
                return _SpendInfo('p2sh_multisig', redeem_script, False, value, multisig[0], multisig[1],
                                  redeem_script=redeem_script)
        _logger.info("Input %d: unsupported script type" % index_n)
        return None

    def _signature_hash(self, index_n, spend, hash_type):
        t = Transaction.parse_bytes(self.tx.raw, strict=False, network=self.network)
        t.witness_type = 'segwit' if spend.segwit else 'legacy'
        inp = t.inputs[index_n]
        inp.value = spend.value
        if spend.segwit:
            inp.redeemscript = spend.script_code
            inp.witness_type = 'segwit'
        else:
            inp.script_type = 'sig_pubkey'
            inp.locking_script = spend.script_code
        return t.signature_hash(index_n, hash_type, t.witness_type)

    def _signing_keys(self, keys, psbt_input, spend):
        """Private keys that sign this input: matching keys and keys derived from HD keys by BIP32 origin"""
        candidates = list(keys)
        for public_key, (fingerprint, path) in psbt_input.bip32_derivations.items():
            for k in keys:
                if isinstance(k, HDKey) and k.is_private and k.depth == 0 and k.fingerprint == fingerprint:
                    derived = k.key_for_path(path_to_string(path))
                    if derived.public_byte == public_key:
                        candidates.append(derived)
        signing_keys = {}
        for k in candidates:
            if not k.is_private:
                continue
            for public_byte in (k.public_byte, k.public_uncompressed_byte):
                if public_byte in spend.public_keys or \
                        (spend.public_hash and hash160(public_byte) == spend.public_hash):
                    signing_keys[public_byte] = k
        return signing_keys

    def sign(self, keys, hash_type=None):
        """
        Signer: sign every input that one of the keys can sign and add the signatures to the PSBT. Inputs that are
        final, lack their UTXO or have scripts that do not match it are left unchanged.

        Keys can be private keys of the inputs, or master private keys (HDKey) from which the input keys are derived
        with the BIP32 derivations in the PSBT.

        :param keys: Private keys as :class:`Key` or :class:`HDKey` objects, WIF strings or bytes
        :type keys: list, HDKey, Key, str, bytes
        :param hash_type: Signature hash type. Default is the PSBT_IN_SIGHASH_TYPE of the input or SIGHASH_ALL. An
            input with a different PSBT_IN_SIGHASH_TYPE is not signed.
        :type hash_type: int

        :return int: Number of signatures added
        """
        if not isinstance(keys, list):
            keys = [keys]
        keys = [_as_key(k, self.network) for k in keys]
        n_signatures = 0
        for n, psbt_input in enumerate(self.inputs):
            if psbt_input.is_final:
                continue
            spend = self._spend_info(n)
            if spend is None:
                continue
            input_hash_type = psbt_input.sighash_type
            sig_hash_type = hash_type or input_hash_type or SIGHASH_ALL
            if input_hash_type is not None and sig_hash_type != input_hash_type:
                _logger.info("Input %d: sighash type %d differs from PSBT_IN_SIGHASH_TYPE" % (n, sig_hash_type))
                continue
            if (sig_hash_type & ~SIGHASH_ANYONECANPAY) not in (SIGHASH_ALL, SIGHASH_NONE, SIGHASH_SINGLE):
                raise PSBTError("Unsupported sighash type %d on input %d" % (sig_hash_type, n))
            if (sig_hash_type & 0x1f) == SIGHASH_SINGLE and n >= len(self.tx.outputs):
                raise PSBTError("SIGHASH_SINGLE needs an output with the same index as input %d" % n)
            signing_keys = self._signing_keys(keys, psbt_input, spend)
            if not signing_keys:
                continue
            sighash = self._signature_hash(n, spend, sig_hash_type)
            for public_byte, key in signing_keys.items():
                if public_byte in psbt_input.partial_sigs:
                    continue
                signature = sign(sighash, key, hash_type=sig_hash_type)
                psbt_input.add_partial_sig(public_byte, signature.as_der_encoded())
                n_signatures += 1
        return n_signatures

    def combine(self, *others):
        """
        Combiner: merge the key-value pairs of other PSBTs for the same transaction, for instance PSBTs signed by
        different cosigners. Returns a new PSBT.

        :param others: PSBTs to combine with this one
        :type others: PSBT

        :return PSBT:
        """
        combined = PSBT.parse_bytes(self.as_bytes(), network=self.network)
        for other in others:
            if other.tx.raw != self.tx.raw:
                raise PSBTError("Can not combine PSBTs for different transactions")
            combined.global_map.pairs.update(other.global_map.pairs)
            for mine, theirs in zip(combined.inputs + combined.outputs, other.inputs + other.outputs):
                mine.pairs.update(theirs.pairs)
        combined._check()
        return combined

    def finalize(self):
        """
        Finalizer: build the final scriptSig and witness of every input that has enough signatures, and remove the
        fields that are not needed any more. Inputs without enough signatures are left unchanged.

        :return bool: True if all inputs are final
        """
        for n, psbt_input in enumerate(self.inputs):
            if psbt_input.is_final:
                continue
            spend = self._spend_info(n)
            if spend is None:
                continue
            partial_sigs = psbt_input.partial_sigs
            if psbt_input.sighash_type is not None and \
                    any(sig[-1] != psbt_input.sighash_type for sig in partial_sigs.values()):
                raise PSBTError("Signature on input %d does not use the PSBT_IN_SIGHASH_TYPE of the input" % n)
            if spend.public_keys:
                signatures = [partial_sigs[k] for k in spend.public_keys if k in partial_sigs]
                if len(signatures) < spend.sigs_required:
                    continue
                stack = [b''] + signatures[:spend.sigs_required]
                witness_or_redeem = spend.witness_script if spend.segwit else spend.redeem_script
                stack.append(witness_or_redeem)
            else:
                signed = [(k, s) for k, s in partial_sigs.items() if hash160(k) == spend.public_hash]
                if not signed:
                    continue
                stack = [signed[0][1], signed[0][0]]
            if spend.segwit:
                script_sig = data_pack(spend.redeem_script) if spend.redeem_script else b''
                witness = stack
            else:
                script_sig = b''.join(data_pack(item) if item else b'\x00' for item in stack)
                witness = None
            utxo_pairs = {k: v for k, v in psbt_input.pairs.items()
                          if _key_type(k)[0] in (PSBT_IN_NON_WITNESS_UTXO, PSBT_IN_WITNESS_UTXO)
                          or _key_type(k)[0] > PSBT_IN_HASH256}
            psbt_input.pairs = utxo_pairs
            if script_sig:
                psbt_input._set(PSBT_IN_FINAL_SCRIPTSIG, script_sig)
            if witness is not None:
                psbt_input._set(PSBT_IN_FINAL_SCRIPTWITNESS, _ser_witness_stack(witness))
        return self.is_final

    def extract(self):
        """
        Transaction extractor: return the signed transaction. All inputs must be final, see :func:`finalize`.

        :return Transaction:
        """
        if not self.is_final:
            raise PSBTError("Can not extract transaction, not all inputs are final")
        script_sigs = [i.final_script_sig or b'' for i in self.inputs]
        witnesses = [i.final_script_witness or [] for i in self.inputs]
        raw = self.tx.serialize(script_sigs, witnesses)
        return Transaction.parse_bytes(raw, strict=False, network=self.network)

    @classmethod
    def from_transaction(cls, t):
        """
        Creator and updater: create a PSBT for a :class:`Transaction` object. Signatures are left out of the
        unsigned transaction. What the transaction knows about its inputs is added: the value and locking script
        of segwit inputs, the redeem and witness scripts and signatures. Inputs which are fully signed get their
        final scriptSig and witness.

        Legacy (non-segwit) inputs also need the full previous transaction before a BIP174 signer will sign them,
        which can be added with :func:`PSBTInput.set_non_witness_utxo`.

        :param t: Transaction
        :type t: Transaction

        :return PSBT:
        """
        unsigned = t.version[::-1] + int_to_varbyteint(len(t.inputs))
        for i in t.inputs:
            unsigned += i.prev_txid[::-1] + i.output_n[::-1] + b'\x00' + i.sequence.to_bytes(4, 'little')
        unsigned += int_to_varbyteint(len(t.outputs))
        for o in t.outputs:
            unsigned += int(o.value).to_bytes(8, 'little') + _ser_string(o.lock_script)
        unsigned += t.locktime.to_bytes(4, 'little')
        psbt = cls(unsigned, network=t.network.name)

        for psbt_input, i in zip(psbt.inputs, t.inputs):
            script_pubkey, redeem_script, witness_script = _input_scripts(i)
            if i.witness_type in ('segwit', 'p2sh-segwit') and i.value and script_pubkey:
                witness_utxo = int(i.value).to_bytes(8, 'little') + _ser_string(script_pubkey)
                psbt_input._set(PSBT_IN_WITNESS_UTXO, witness_utxo)
            if redeem_script:
                psbt_input.redeem_script = redeem_script
            if witness_script:
                psbt_input.witness_script = witness_script
            for sig in i.signatures:
                if sig.public_key:
                    psbt_input.add_partial_sig(sig.public_key.public_byte, sig.as_der_encoded())
            if len(i.signatures) >= max(i.sigs_required or 1, 1) and (i.unlocking_script or i.witnesses):
                if i.unlocking_script:
                    psbt_input._set(PSBT_IN_FINAL_SCRIPTSIG, i.unlocking_script)
                if i.witnesses and i.witness_type != 'legacy':
                    witnesses = [b'' if w == b'\0' else w for w in i.witnesses]
                    psbt_input._set(PSBT_IN_FINAL_SCRIPTWITNESS, _ser_witness_stack(witnesses))
                if psbt_input.is_final:
                    psbt_input.pairs = {k: v for k, v in psbt_input.pairs.items()
                                        if _key_type(k)[0] in (PSBT_IN_WITNESS_UTXO, PSBT_IN_FINAL_SCRIPTSIG,
                                                               PSBT_IN_FINAL_SCRIPTWITNESS)}
        return psbt


def _as_key(key, network):
    """Key object for a key given as Key, HDKey, WIF or bytes. Extended private keys become HDKey objects"""
    if isinstance(key, (HDKey, Key)):
        return key
    if isinstance(key, str) and key[1:4] == 'prv':
        return HDKey(key, network=network)
    return Key(key, network=network)


def _input_scripts(i):
    """Locking script, redeem script and witness script of a bitcoinlib Input, where they can be determined"""
    if i.script_type == 'p2sh_multisig' or (i.script_type == 'p2sh_p2wsh'):
        multisig_script = i.redeemscript
        if not multisig_script:
            return None, None, None
        if i.witness_type == 'segwit':
            return _p2wsh_script(multisig_script), None, multisig_script
        if i.witness_type == 'p2sh-segwit':
            redeem = _p2wsh_script(multisig_script)
            return _p2sh_script(redeem), redeem, multisig_script
        return _p2sh_script(multisig_script), multisig_script, None
    if i.script_type in ('sig_pubkey', 'p2sh_p2wpkh') and i.public_hash:
        if i.witness_type == 'segwit':
            return _p2wpkh_script(i.public_hash), None, None
        if i.witness_type == 'p2sh-segwit' or i.script_type == 'p2sh_p2wpkh':
            redeem = _p2wpkh_script(i.public_hash)
            return _p2sh_script(redeem), redeem, None
        return _p2pkh_script(i.public_hash), None, None
    return None, None, None
