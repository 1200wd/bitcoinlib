# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Public key cryptography and Hierarchical Deterministic Key Management
#    © 2016-2026 Jun - 1200 Web Development <http://1200wd.com/>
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

import hmac
import random
import collections
import json
from binascii import b2a_base64, a2b_base64

from bitcoinlib.networks import Network, network_by_value, wif_prefix_search
from bitcoinlib.config.secp256k1 import *
from bitcoinlib.encoding import *
from bitcoinlib.mnemonic import Mnemonic

rfc6979_warning_given = False
if USE_COINCURVE:
    import coincurve
    from coincurve.utils import DEFAULT_NONCE
else:
    import ecdsa

_logger = logging.getLogger(__name__)


class BKeyError(Exception):
    """
    Handle Key class Exceptions

    """

    def __init__(self, msg=''):
        self.msg = msg
        _logger.error(msg)

    def __str__(self):
        return self.msg


def check_network_and_key(key, network=None, kf_networks=None, default_network=DEFAULT_NETWORK):
    """
    Check if a given key corresponds with the given network and return network if it does. If no network is specified,
    this method tries to extract the network from the key. If no network can be extracted from the key, the
    default network will be returned.

    >>> check_network_and_key('L4dTuJf2ceEdWDvCPsLhYf8GiiuYqXtqfbcKdC21BPDvEM1ykJRC')
    'bitcoin'
    
    A BKeyError will be raised if the key does not correspond with the network or if multiple networks are found.
    
    :param key: Key in any format recognized by get_key_format function
    :type key: str, int, bytes
    :param network: Optional network. Method raises BKeyError if keys belong to another network
    :type network: str, None
    :param kf_networks: Optional list of networks, which is returned by get_key_format. If left empty, the get_key_format function will be called.
    :type kf_networks: list, None
    :param default_network: Specify different default network, leave empty for default (bitcoin)
    :type default_network: str, None
    
    :return str: Network name
    """
    if not kf_networks:
        kf = get_key_format(key)
        if kf['networks']:
            kf_networks = kf['networks']
    if kf_networks:
        if network is not None and network not in kf_networks:
            raise BKeyError("Specified key %s is from different network then specified: %s" % (kf_networks, network))
        elif network is None and len(kf_networks) == 1:
            return kf_networks[0]
        elif network is None and len(kf_networks) > 1:
            if default_network in kf_networks:
                return default_network
            elif 'testnet' in kf_networks:
                return 'testnet'
            raise BKeyError("Could not determine network of specified key, multiple networks found: %s" % kf_networks)
    if network is None:
        return default_network
    else:
        return network


def get_key_format(key, is_private=None):
    """
    Determines the type (private or public), format and network key.

    This method does not validate if a key is valid.

    >>> get_key_format('L4dTuJf2ceEdWDvCPsLhYf8GiiuYqXtqfbcKdC21BPDvEM1ykJRC')
    {'format': 'wif_compressed', 'networks': ['bitcoin', 'regtest'], 'is_private': True, 'script_types': [], 'witness_types': ['segwit'], 'multisig': [False]}

    >>> get_key_format('becc7ac3b383cd609bd644aa5f102a811bac49b6a34bbd8afe706e32a9ac5c5e')
    {'format': 'hex', 'networks': None, 'is_private': True, 'script_types': [], 'witness_types': ['segwit'], 'multisig': [False]}

    >>> get_key_format('Zpub6vZyhw1ShkEwNxtqfjk7jiwoEbZYMJdbWLHvEwo6Ns2fFc9rdQn3SerYFQXYxtZYbA8a1d83shW3g4WbsnVsymy2L8m7wpeApiuPxug3ARu')
    {'format': 'hdkey_public', 'networks': ['bitcoin', 'regtest'], 'is_private': False, 'script_types': ['p2wsh'], 'witness_types': ['segwit'], 'multisig': [True]}

    :param key: Any private or public key
    :type key: str, int, bytes
    :param is_private: Is key private or not?
    :type is_private: bool

    :return dict: Dictionary with format, network and is_private
    """
    if not key:
        raise BKeyError("Key empty, please specify a valid key")
    key_format = ""
    networks = None
    script_types = []
    witness_types = [DEFAULT_WITNESS_TYPE]
    multisig = [False]

    # if isinstance(key, bytes) and len(key) in [128, 130]:
    #     key = to_hexstring(key)
    if not (is_private is None or isinstance(is_private, bool)):
        raise BKeyError("Attribute 'is_private' must be False or True")
    elif isinstance(key, numbers.Number):
        key_format = 'decimal'
        is_private = True
    elif isinstance(key, bytes) and len(key) in [33, 65] and key[:1] in [b'\2', b'\3']:
        key_format = 'bin_compressed'
        is_private = False
    elif isinstance(key, bytes) and (len(key) in [33, 65] and key[:1] == b'\4'):
        key_format = 'bin'
        is_private = False
    elif isinstance(key, bytes) and len(key) == 33 and key[-1:] == b'\1':
        key_format = 'bin_compressed'
        is_private = True
    elif isinstance(key, bytes) and len(key) == 32:
        key_format = 'bin'
        is_private = True
    elif isinstance(key, tuple):
        key_format = 'point'
        is_private = False
    elif len(key) == 130 and key[:2] == '04' and not is_private:
        key_format = 'public_uncompressed'
        is_private = False
    elif len(key) == 128:
        key_format = 'hex'
        if is_private is None:
            is_private = True
    elif len(key) == 66 and key[:2] in ['02', '03'] and not is_private:
        key_format = 'public'
        is_private = False
    elif len(key) == 64:
        key_format = 'hex'
        if is_private is None:
            is_private = True
    elif len(key) == 66 and key[-2:] in ['01'] and not (is_private is False):
        key_format = 'hex_compressed'
        is_private = True
    elif len(key) == 58 and key[:2] == '6P':
        key_format = 'wif_protected'
        is_private = True
    elif isinstance(key, TYPE_TEXT) and len(key.split(' ')) > 1:
        key_format = 'mnemonic'
        is_private = True
    else:
        try:
            key_hex = change_base(key, 58, 16)
            prefix_data = wif_prefix_search(key_hex[:8])
            if prefix_data:
                networks = list(dict.fromkeys([n['network'] for n in prefix_data]))
                if is_private is None and len(set([n['is_private'] for n in prefix_data])) > 1:
                    raise BKeyError("Cannot determine if key is private or public, please specify is_private "
                                    "attribute")
                is_private = prefix_data[0]['is_private']
                script_types = list(dict.fromkeys([n['script_type'] for n in prefix_data]))
                witness_types = list(dict.fromkeys([n['witness_type'] for n in prefix_data]))
                multisig = list(dict.fromkeys([n['multisig'] for n in prefix_data]))
                key_format = 'hdkey_public'
                if is_private:
                    key_format = 'hdkey_private'
            else:
                networks = network_by_value('prefix_wif', key_hex[:2])
                if networks:
                    # Compressed WIF: version byte, 32-byte key, 0x01 and checksum (38 bytes)
                    if (len(key_hex) + 1) // 2 == 38 and key_hex[-10:-8] == '01':
                        key_format = 'wif_compressed'
                    else:
                        key_format = 'wif'
                    is_private = True
        except (TypeError, EncodingError):
            pass
    if not key_format:
        try:
            int(key)
            if 70 < len(key) < 78:
                key_format = 'decimal'
                is_private = True
        except (TypeError, ValueError):
            pass
    if not key_format:
        try:
            da = deserialize_address(key)
            key_format = 'address'
            networks = da['network']
            is_private = False
            script_types = da['script_type']
        except (EncodingError, TypeError):
            pass
    if not key_format:
        raise BKeyError("Unrecognised key format")
    else:
        return {
            "format": key_format,
            "networks": networks,
            "is_private": is_private,
            "script_types": script_types,
            "witness_types": witness_types,
            "multisig": multisig
        }


def deserialize_address(address, encoding=None, network=None):
    """
    Deserialize address. Calculate public key hash and try to determine script type and network.

    The 'network' dictionary item with contains the network with the highest priority if multiple networks are found. Same applies for the script type.

    Specify the network argument if the network is known to avoid unexpected results.

    If more networks and or script types are found you can find these in the 'networks' field.

    >>> deserialize_address('1Khyc5eUddbhYZ8bEZi9wiN8TrmQ8uND4j')
    {'address': '1Khyc5eUddbhYZ8bEZi9wiN8TrmQ8uND4j', 'encoding': 'base58', 'public_key_hash': 'cd322766c02e7c37c3e3f9b825cd41ffbdcd17d7', 'public_key_hash_bytes': b"\\xcd2'f\\xc0.|7\\xc3\\xe3\\xf9\\xb8%\\xcdA\\xff\\xbd\\xcd\\x17\\xd7", 'prefix': b'\\x00', 'network': 'bitcoin', 'script_type': 'p2pkh', 'witness_type': 'legacy', 'networks': ['bitcoin', 'regtest'], 'checksum': b'\\xcf\\xa4I0', 'witver': None, 'raw': b"\\x00\\xcd2'f\\xc0.|7\\xc3\\xe3\\xf9\\xb8%\\xcdA\\xff\\xbd\\xcd\\x17\\xd7\\xcf\\xa4I0"}

    :param address: A base58 or bech32 encoded address
    :type address: str
    :param encoding: Encoding scheme used for address encoding. Attempts to guess encoding if not specified.
    :type encoding: str
    :param network: Specify network filter, i.e.: bitcoin, testnet, litecoin, etc. Wil trigger check if address is valid for this network
    :type network: str

    :return dict: with information about this address
    """

    if encoding is None or encoding == 'base58':
        try:
            address_bytes = change_base(address, 58, 256, 25)
        except EncodingError:
            pass
        else:
            check = address_bytes[-4:]
            key_hash = address_bytes[:-4]
            checksum = double_sha256(key_hash)[0:4]
            if check != checksum and encoding == 'base58':
                raise BKeyError("Invalid address %s, checksum incorrect" % address)
            elif check == checksum:
                address_prefix = key_hash[0:1]
                networks_p2pkh = network_by_value('prefix_address', address_prefix.hex())
                networks_p2sh = network_by_value('prefix_address_p2sh', address_prefix.hex())
                public_key_hash = key_hash[1:]
                script_type = ''
                witness_type = ''
                networks = []
                if networks_p2pkh and not networks_p2sh:
                    script_type = 'p2pkh'
                    witness_type = 'legacy'
                    networks = networks_p2pkh
                elif networks_p2sh:
                    script_type = 'p2sh'
                    networks = networks_p2sh
                if network:
                    if network not in networks:
                        raise BKeyError("Network %s not found in extracted networks: %s" % (network, networks))
                elif len(networks) >= 1:
                    network = networks[0]
                return {
                    'address': address,
                    'encoding': 'base58',
                    'public_key_hash': '' if not public_key_hash else public_key_hash.hex(),
                    'public_key_hash_bytes': public_key_hash,
                    'prefix': address_prefix,
                    'network': network,
                    'script_type': script_type,
                    'witness_type': witness_type,
                    'networks': networks,
                    'checksum': checksum,
                    'witver': None,
                    'raw': address_bytes,
                }
    if encoding == 'bech32' or encoding is None:
        try:
            pkh_incl = addr_bech32_to_pubkeyhash(address, include_witver=True)
            public_key_hash = pkh_incl[2:]
            witver = pkh_incl[0] - 0x50 if pkh_incl[0] else 0
            prefix = address[:address.rfind('1')].lower()
            networks = network_by_value('prefix_bech32', prefix)
            witness_type = 'segwit' if not witver else 'taproot'
            if not witver:
                script_type = 'p2wpkh' if len(public_key_hash) == 20 else 'p2wsh'
            elif witver == 1 and len(public_key_hash) == 32:
                script_type = 'p2tr'
            else:
                # No spending rules are defined for other witness versions and program lengths
                script_type = 'unknown'
            return {
                'address': address,
                'encoding': 'bech32',
                'public_key_hash': '' if not public_key_hash else public_key_hash.hex(),
                'public_key_hash_bytes': public_key_hash,
                'prefix': prefix,
                'network': '' if not networks else networks[0],
                'script_type': script_type,
                'witness_type': witness_type,
                'networks': networks,
                'checksum': addr_bech32_checksum(address),
                'witver': witver,
                'raw': pkh_incl,
            }
        except EncodingError as err:
            raise EncodingError("Invalid address %s: %s" % (address, err))
    else:
        raise EncodingError("Address %s is not in specified encoding %s" % (address, encoding))


def addr_convert(addr, prefix, encoding=None, to_encoding=None):
    """
    Convert address to another encoding and/or address with another prefix.

    >>> addr_convert('1GMDUKLom6bJuY37RuFNc6PHv1rv2Hziuo', prefix='bc', to_encoding='bech32')
    'bc1q4pwfmstmw8q80nxtxud2h42lev9xzcjqwqyq7t'

    :param addr: Base58 address
    :type addr: str
    :param prefix: New address prefix
    :type prefix: str, bytes
    :param encoding: Encoding of original address: base58 or bech32. Leave empty to extract from address
    :type encoding: str
    :param to_encoding: Encoding of converted address: base58 or bech32. Leave empty use same encoding as original address
    :type to_encoding: str

    :return str: New converted address
    """

    if encoding is None:
        da = deserialize_address(addr)
        encoding = da['encoding']
    pkh = addr_to_pubkeyhash(addr, encoding=encoding)
    if to_encoding is None:
        to_encoding = encoding
    if isinstance(prefix, TYPE_TEXT) and to_encoding == 'base58':
        prefix = to_hexstring(prefix)
    return pubkeyhash_to_addr(pkh, prefix=prefix, encoding=to_encoding)


def path_expand(path, path_template=None, level_offset=None, account_id=0, cosigner_id=0, purpose=84,
                address_index=0, change=0, witness_type=DEFAULT_WITNESS_TYPE, multisig=False, network=DEFAULT_NETWORK):
    """
    Create key path. Specify part of key path and path settings

    >>> path_expand([10, 20], witness_type='segwit')
    ['m', "84'", "0'", "0'", '10', '20']

    :param path: Part of path, for example [0, 2] for change=0 and address_index=2
    :type path: list, str
    :param path_template: Template for path to create, default is BIP 44: ["m", "purpose'", "coin_type'",  "account'", "change", "address_index"]
    :type path_template: list
    :param level_offset: Just create part of path. For example -2 means create path with the last 2 items (change, address_index) or 1 will return the master key 'm'
    :type level_offset: int
    :param account_id: Account ID
    :type account_id: int
    :param cosigner_id: ID of cosigner
    :type cosigner_id: int
    :param purpose: Purpose value
    :type purpose: int
    :param address_index: Index of key, normally provided to 'path' argument
    :type address_index: int
    :param change: Change key = 1 or normal = 0, normally provided to 'path' argument
    :type change: int
    :param witness_type: Witness type for paths with a script ID, specify 'p2sh-segwit' or 'segwit'
    :type witness_type: str
    :param multisig: Is path for multisig keys?
    :type multisig: bool
    :param network: Network name. Leave empty for default network
    :type network: str

    :return list:
    """
    if isinstance(path, TYPE_TEXT):
        path = path.split('/')
    if not path_template:
        path_template, purpose, _ = get_key_structure_data(witness_type, multisig)
    if not isinstance(path, list):
        raise BKeyError("Please provide path as list with at least 1 item. Wallet key path format is %s" %
                        path_template)
    if len(path) > len(path_template):
        raise BKeyError("Invalid path provided. Path should be shorter than %d items. "
                        "Wallet key path format is %s" % (len(path_template), path_template))

    # If path doesn't start with m/M complement path
    poppath = deepcopy(path)
    if path == [] or path[0] not in ['m', 'M']:
        wallet_key_path = path_template
        if level_offset:
            wallet_key_path = wallet_key_path[:level_offset]
        new_path = []
        for pi in wallet_key_path[::-1]:
            if not len(poppath):
                new_path.append(pi)
            else:
                new_path.append(poppath.pop())
        new_path = new_path[::-1]
    else:
        new_path = deepcopy(path)

    # Replace variable names in path with corresponding values
    # network, account_id, _ = self._get_account_defaults(network, account_id)
    script_type_id = 1 if witness_type == 'p2sh-segwit' else 2
    var_defaults = {
        'network': network,
        'account': account_id,
        'purpose': purpose,
        'coin_type': Network(network).bip44_cointype,
        'script_type': script_type_id,
        'cosigner_index': cosigner_id,
        'change': change,
        'address_index': address_index
    }
    npath = new_path
    for i, pi in enumerate(new_path):
        if not isinstance(pi, TYPE_TEXT):
            pi = str(pi)
        if pi in "mM":
            continue
        hardened = False
        varname = pi
        if pi[-1:] == "'" or (pi[-1:] in "HhPp" and pi[:-1].isdigit()):
            varname = pi[:-1]
            hardened = True
        if path_template[i][-1:] == "'":
            hardened = True
        new_varname = (str(var_defaults[varname]) if varname in var_defaults else varname)
        if new_varname == varname and not new_varname.isdigit():
            raise BKeyError("Variable %s not found in Key structure definitions in main.py" % varname)
        if varname == 'address_index' and address_index is None:
            raise BKeyError("Please provide value for 'address_index' or 'path'")
        npath[i] = new_varname + ("'" if hardened else '')
    if "None'" in npath or "None" in npath:
        raise BKeyError("Could not parse all variables in path %s" % npath)
    return npath


def bip38_decrypt(encrypted_privkey, password):
    """
    BIP0038 non-ec-multiply decryption. Returns WIF private key.
    Based on code from https://github.com/nomorecoin/python-bip38-testing
    This method is called by Key class init function when importing BIP0038 key.

    :param encrypted_privkey: Encrypted private key using WIF protected key format
    :type encrypted_privkey: str
    :param password: Required password for decryption
    :type password: str

    :return tuple (bytes, bytes, boolean, dict): (Private Key bytes, 4 byte address hash for verification, compressed?, dictionary with additional info)
    """
    d = change_base(encrypted_privkey, 58, 256)
    identifier = d[0:2]
    flagbyte = d[2:3]
    address_hash: bytes = d[3:7]
    if identifier == BIP38_EC_MULTIPLIED_PRIVATE_KEY_PREFIX:
        owner_entropy: bytes = d[7:15]
        encrypted_half_1_half_1: bytes = d[15:23]
        encrypted_half_2: bytes = d[23:-4]

        lot_and_sequence = None
        if flagbyte in [BIP38_MAGIC_LOT_AND_SEQUENCE_UNCOMPRESSED_FLAG, BIP38_MAGIC_LOT_AND_SEQUENCE_COMPRESSED_FLAG,
                        b'\x0c', b'\x14', b'\x1c', b'\x2c', b'\x34', b'\x3c']:
            owner_salt: bytes = owner_entropy[:4]
            lot_and_sequence = owner_entropy[4:]
        else:
            owner_salt: bytes = owner_entropy

        pass_factor = scrypt_hash(password, owner_salt, 32, 16384, 8, 8)
        if lot_and_sequence:
            pass_factor: bytes = double_sha256(pass_factor + owner_entropy)
        if int.from_bytes(pass_factor, 'big') == 0 or int.from_bytes(pass_factor, 'big') >= secp256k1_n:
            raise ValueError("Invalid EC encrypted WIF (Wallet Import Format)")

        pre_public_key = HDKey(pass_factor).public_byte
        salt = address_hash + owner_entropy
        encrypted_seed_b: bytes = scrypt_hash(pre_public_key, salt, 64, 1024, 1, 1)
        key: bytes = encrypted_seed_b[32:]

        aes = AES.new(key, AES.MODE_ECB)
        encrypted_half_1_half_2_seed_b_last_3 = (
                int.from_bytes(aes.decrypt(encrypted_half_2), 'big') ^
                int.from_bytes(encrypted_seed_b[16:32], 'big')).to_bytes(16, 'big')
        encrypted_half_1_half_2: bytes = encrypted_half_1_half_2_seed_b_last_3[:8]
        encrypted_half_1: bytes = (
                encrypted_half_1_half_1 + encrypted_half_1_half_2
        )

        seed_b: bytes = ((
                                 int.from_bytes(aes.decrypt(encrypted_half_1), 'big') ^
                                 int.from_bytes(encrypted_seed_b[:16], 'big')).to_bytes(16, 'big') +
                         encrypted_half_1_half_2_seed_b_last_3[8:])

        factor_b: bytes = double_sha256(seed_b)
        if int.from_bytes(factor_b, 'big') == 0 or int.from_bytes(factor_b, 'big') >= secp256k1_n:
            raise ValueError("Invalid EC encrypted WIF (Wallet Import Format)")

        private_key = HDKey(pass_factor) * HDKey(factor_b)
        compressed = False
        public_key = private_key.public_uncompressed_hex
        if flagbyte in [BIP38_MAGIC_NO_LOT_AND_SEQUENCE_COMPRESSED_FLAG, BIP38_MAGIC_LOT_AND_SEQUENCE_COMPRESSED_FLAG,
                        b'\x28', b'\x2c', b'\x30', b'\x34', b'\x38', b'\x3c', b'\xe0', b'\xe8', b'\xf0', b'\xf8']:
            public_key: str = private_key.public_compressed_hex
            compressed = True

        address = private_key.address(compressed=compressed)
        address_hash_check = double_sha256(bytes(address, 'utf8'))[:4]
        if address_hash_check != address_hash:
            raise ValueError("Address hash has invalid checksum")
        wif = private_key.wif()
        lot = None
        sequence = None
        if lot_and_sequence:
            sequence = int.from_bytes(lot_and_sequence, 'big') % 4096
            lot = int.from_bytes(lot_and_sequence, 'big') // 4096

        retdict = dict(
            wif=wif,
            private_key=private_key.private_hex,
            public_key=public_key,
            seed=seed_b.hex(),
            address=address,
            lot=lot,
            sequence=sequence
        )
        return private_key.private_byte, address_hash, compressed, retdict
    elif identifier == BIP38_NO_EC_MULTIPLIED_PRIVATE_KEY_PREFIX:
        d = d[3:]
        if flagbyte == b'\xc0':
            compressed = False
        elif flagbyte == b'\xe0' or flagbyte == b'\x20':
            compressed = True
        else:
            raise EncodingError("Unrecognised password protected key format. Flagbyte incorrect.")
        if isinstance(password, str):
            password = password.encode('utf-8')
        addresshash = d[0:4]
        d = d[4:-4]

        key = scrypt_hash(password, addresshash, 64, 16384, 8, 8)
        derivedhalf1 = key[0:32]
        derivedhalf2 = key[32:64]
        encryptedhalf1 = d[0:16]
        encryptedhalf2 = d[16:32]

        # aes = pyaes.AESModeOfOperationECB(derivedhalf2)
        aes = AES.new(derivedhalf2, AES.MODE_ECB)
        decryptedhalf2 = aes.decrypt(encryptedhalf2)
        decryptedhalf1 = aes.decrypt(encryptedhalf1)
        priv = decryptedhalf1 + decryptedhalf2
        priv = (int.from_bytes(priv, 'big') ^ int.from_bytes(derivedhalf1, 'big')).to_bytes(32, 'big')
        return priv, addresshash, compressed, {}
    else:
        raise EncodingError("Unknown BIP38 identifier, value must be 0x0142 (non-EC-multiplied) or "
                            "0x0143 (EC-multiplied)")


def bip38_encrypt(private_hex, address, password, flagbyte=b'\xe0'):
    """
    BIP0038 non-ec-multiply encryption. Returns BIP0038 encrypted private key
    Based on code from https://github.com/nomorecoin/python-bip38-testing

    :param private_hex: Private key in hex format
    :type private_hex: str
    :param address: Address string
    :type address: str
    :param password: Required password for encryption
    :type password: str
    :param flagbyte: Flagbyte prefix for WIF
    :type flagbyte: bytes

    :return str: BIP38 password encrypted private key
    """
    if isinstance(address, str):
        address = address.encode('utf-8')
    if isinstance(password, str):
        password = password.encode('utf-8')
    addresshash = double_sha256(address)[0:4]
    key = scrypt_hash(password, addresshash, 64, 16384, 8, 8)
    derivedhalf1 = key[0:32]
    derivedhalf2 = key[32:64]
    aes = AES.new(derivedhalf2, AES.MODE_ECB)
    # aes = pyaes.AESModeOfOperationECB(derivedhalf2)
    encryptedhalf1 = \
        aes.encrypt((int(private_hex[0:32], 16) ^ int.from_bytes(derivedhalf1[0:16], 'big')).to_bytes(16, 'big'))
    encryptedhalf2 = \
        aes.encrypt((int(private_hex[32:64], 16) ^ int.from_bytes(derivedhalf1[16:32], 'big')).to_bytes(16, 'big'))
    encrypted_privkey = b'\x01\x42' + flagbyte + addresshash + encryptedhalf1 + encryptedhalf2
    encrypted_privkey += double_sha256(encrypted_privkey)[:4]
    return base58encode(encrypted_privkey)


def bip38_intermediate_password(passphrase, lot=None, sequence=None, owner_salt=None):
    """
    Intermediate passphrase generator for EC multiplied BIP38 encrypted private keys.
    Source: https://github.com/meherett/python-bip38/blob/master/bip38/bip38.py

    Use intermediate password to create an encrypted WIF key with the :func:`bip38_create_new_encrypted_wif` method.

    :param passphrase: Passphrase or password text
    :type passphrase: str
    :param lot: Lot number  between 100000 <= lot <= 999999 range, default to ``None``
    :type lot: int
    :param sequence: Sequence number  between 0 <= sequence <= 4095 range, default to ``None``
    :type sequence: int
    :param owner_salt: Owner salt, 8 random bytes by default, drawn on each call
    :type owner_salt: str, bytes

    :returns str: Intermediate passphrase

    >>> bip38_intermediate_password(passphrase="TestingOneTwoThree", lot=199999, sequence=1, owner_salt="75ed1cdeb254cb38")
    'passphraseb7ruSN4At4Rb8hPTNcAVezfsjonvUs4Qo3xSp1fBFsFPvVGSbpP2WTJMhw3mVZ'

    """
    if owner_salt is None:
        owner_salt = os.urandom(8)

    owner_salt = to_bytes(owner_salt)
    if len(owner_salt) not in [4, 8]:
        raise ValueError(f"Invalid owner salt length (expected: 4 or 8 bytes, got: {len(owner_salt)})")
    if len(owner_salt) == 4 and (lot is None or sequence is None):
        raise ValueError(f"Invalid owner salt length for non lot/sequence (expected: 8 bytes, got:"
                         f" {len(owner_salt)})")
    if (lot is None) != (sequence is None):
        raise ValueError(f"Both lot & sequence are required, got: (lot {lot}) (sequence {sequence})")

    if lot is not None and sequence is not None:
        lot, sequence = int(lot), int(sequence)
        if not 100000 <= lot <= 999999:
            raise ValueError(f"Invalid lot, (expected: 100000 <= lot <= 999999, got: {lot})")
        if not 0 <= sequence <= 4095:
            raise ValueError(f"Invalid sequence, (expected: 0 <= sequence <= 4095, got: {sequence})")

        pre_factor = scrypt_hash(unicodedata.normalize("NFC", passphrase), owner_salt[:4], 32, 16384, 8, 8)
        owner_entropy = owner_salt[:4] + int.to_bytes((lot * 4096 + sequence), 4, 'big')
        pass_factor = double_sha256(pre_factor + owner_entropy)
        magic = BIP38_MAGIC_LOT_AND_SEQUENCE
    else:
        pass_factor = scrypt_hash(unicodedata.normalize("NFC", passphrase), owner_salt, 32, 16384, 8, 8)
        magic = BIP38_MAGIC_NO_LOT_AND_SEQUENCE
        owner_entropy = owner_salt

    return pubkeyhash_to_addr_base58(magic + owner_entropy + HDKey(pass_factor).public_byte, prefix=b'')


def bip38_create_new_encrypted_wif(intermediate_passphrase, compressed=True, seed=None,
                                   network=DEFAULT_NETWORK):
    """
    Create new encrypted WIF BIP38 EC multiplied key. Use :func:`bip38_intermediate_password` to create an
    intermediate passphrase first.

    :param intermediate_passphrase: Intermediate passphrase text
    :type intermediate_passphrase: str
    :param compressed: Compressed or uncompressed key
    :type compressed: boolean
    :param seed: Seed, 24 random bytes by default, drawn on each call
    :type seed: str, bytes
    :param network: Network name
    :type network: str

    :returns dict: Dictionary with encrypted WIF key and confirmation code

    """
    if seed is None:
        seed = os.urandom(24)

    seed_b = to_bytes(seed)
    intermediate_password_bytes = change_base(intermediate_passphrase, 58, 256)
    check = intermediate_password_bytes[-4:]
    intermediate_decode = intermediate_password_bytes[:-4]
    checksum = double_sha256(intermediate_decode)[0:4]
    if check != checksum:
        raise BKeyError("Invalid BIP38 intermediate passphrase checksum")
    if len(intermediate_decode) != 49:
        raise ValueError(f"Invalid intermediate passphrase length (expected: 49, got: {len(intermediate_decode)})")

    magic: bytes = intermediate_decode[:8]
    owner_entropy: bytes = intermediate_decode[8:16]
    pass_point: bytes = intermediate_decode[16:]

    if magic == BIP38_MAGIC_LOT_AND_SEQUENCE:
        if compressed:
            flag: bytes = BIP38_MAGIC_LOT_AND_SEQUENCE_COMPRESSED_FLAG
        else:
            flag: bytes = BIP38_MAGIC_LOT_AND_SEQUENCE_UNCOMPRESSED_FLAG
    elif magic == BIP38_MAGIC_NO_LOT_AND_SEQUENCE:
        if compressed:
            flag: bytes = BIP38_MAGIC_NO_LOT_AND_SEQUENCE_COMPRESSED_FLAG
        else:
            flag: bytes = BIP38_MAGIC_NO_LOT_AND_SEQUENCE_UNCOMPRESSED_FLAG
    else:
        raise ValueError("Invalid magic bytes, check BIP38 constants")

    factor_b: bytes = double_sha256(seed_b)
    if not 0 < int.from_bytes(factor_b, 'big') < secp256k1_n:
        raise ValueError("Invalid EC encrypted WIF (Wallet Import Format)")

    pk_point = ec_point_multiplication(HDKey(pass_point).public_point(), int.from_bytes(factor_b, 'big'))
    k = HDKey((pk_point[0], pk_point[1]), compressed=compressed, witness_type='legacy', network=network)
    public_key = k.public_hex
    address = k.address()
    address_hash = double_sha256(bytes(address, 'utf8'))[:4]

    salt: bytes = address_hash + owner_entropy
    scrypt_hash_bytes: bytes = scrypt_hash(pass_point, salt, 64, 1024, 1, 1)
    derived_half_1, derived_half_2, key = scrypt_hash_bytes[:16], scrypt_hash_bytes[16:32], scrypt_hash_bytes[32:]

    aes = AES.new(key, AES.MODE_ECB)
    encrypted_half_1 = \
        aes.encrypt((int.from_bytes(seed_b[:16], 'big') ^ int.from_bytes(derived_half_1, 'big')).to_bytes(16, 'big'))
    encrypted_half_2 = \
        aes.encrypt((int.from_bytes((encrypted_half_1[8:] + seed_b[16:]), 'big') ^
                     int.from_bytes(derived_half_2, 'big')).to_bytes(16, 'big'))
    encrypted_wif = pubkeyhash_to_addr_base58(flag + address_hash + owner_entropy + encrypted_half_1[:8] +
                                              encrypted_half_2, prefix=BIP38_EC_MULTIPLIED_PRIVATE_KEY_PREFIX)

    point_b = HDKey(factor_b).public_byte
    point_b_prefix = (int.from_bytes(scrypt_hash_bytes[63:], 'big') & 1 ^
                      int.from_bytes(point_b[:1], 'big')).to_bytes(1, 'big')
    point_b_half_1 = aes.encrypt((int.from_bytes(point_b[1:17], 'big') ^
                                  int.from_bytes(derived_half_1, 'big')).to_bytes(16, 'big'))
    point_b_half_2 = aes.encrypt((int.from_bytes(point_b[17:], 'big') ^
                                  int.from_bytes(derived_half_2, 'big')).to_bytes(16, 'big'))
    encrypted_point_b = point_b_prefix + point_b_half_1 + point_b_half_2
    confirmation_code = pubkeyhash_to_addr_base58(flag + address_hash + owner_entropy + encrypted_point_b,
                                                  prefix=BIP38_CONFIRMATION_CODE_PREFIX)

    return dict(
        encrypted_wif=encrypted_wif,
        confirmation_code=confirmation_code,
        public_key=public_key,
        seed=seed_b,
        compressed=compressed,
        address=address
    )


class Address(object):
    """
    Class to store, convert and analyse various address types as representation of public keys or scripts hashes
    """

    @classmethod
    def parse(cls, address, compressed=None, encoding=None, depth=None, change=None,
              address_index=None, network=None, network_overrides=None):
        """
        Import an address to the Address class. Specify a network if available, otherwise it will be
        derived from the address.

        >>> addr = Address.parse('bc1qyftqrh3hm2yapnhh0ukaht83d02a7pda8l5uhkxk9ftzqsmyu7pst6rke3')
        >>> addr.as_dict()
        {'network': 'bitcoin', '_data': None, 'script_type': 'p2wsh', 'encoding': 'bech32', 'compressed': None, 'witver': 0, 'witness_type': 'segwit', 'depth': None, 'change': None, 'address_index': None, 'prefix': 'bc', 'redeemscript': '', '_hashed_data': None, 'address': 'bc1qyftqrh3hm2yapnhh0ukaht83d02a7pda8l5uhkxk9ftzqsmyu7pst6rke3', 'address_orig': 'bc1qyftqrh3hm2yapnhh0ukaht83d02a7pda8l5uhkxk9ftzqsmyu7pst6rke3'}

        :param address: Address to import
        :type address: str
        :param compressed: Is key compressed or not, default is None
        :type compressed: bool
        :param encoding: Address encoding. Default is base58 encoding, for native segwit addresses specify bech32 encoding. Leave empty to derive from address
        :type encoding: str
        :param depth: Level of depth in BIP32 key path
        :type depth: int
        :param change: Use 0 for normal address/key, and 1 for change address (for returned/change payments)
        :type change: int
        :param address_index: Index of address. Used in BIP32 key paths
        :type address_index: int
        :param network: Specify network filter, i.e.: bitcoin, testnet, litecoin, etc. Wil trigger check if address is valid for this network
        :type network: str
        :param network_overrides: Override network settings for specific prefixes, i.e.: {"prefix_address_p2sh": "32"}. Used by settings in providers.json
        :type network_overrides: dict

        :return Address:
        """
        if encoding is None and address[:3].split("1")[0] in ENCODING_BECH32_PREFIXES:
            encoding = 'bech32'
        addr_dict = deserialize_address(address, encoding=encoding, network=network)
        public_key_hash_bytes = addr_dict['public_key_hash_bytes']
        prefix = addr_dict['prefix']
        if network is None:
            network = addr_dict['network']
        script_type = addr_dict['script_type']
        witness_type = addr_dict['witness_type']
        return Address(hashed_data=public_key_hash_bytes, prefix=prefix, script_type=script_type,
                       witness_type=witness_type, compressed=compressed, encoding=addr_dict['encoding'],
                       witver=addr_dict['witver'] or 0, depth=depth, change=change, address_index=address_index,
                       network=network, network_overrides=network_overrides)

    def __init__(self, data='', hashed_data='', prefix=None, script_type=None,
                 compressed=None, encoding=None, witness_type=None, witver=0, depth=None, change=None,
                 address_index=None, network=DEFAULT_NETWORK, network_overrides=None):
        """
        Initialize an Address object. Specify a public key, redeemscript or a hash.

        >>> addr = Address('03715219f51a2681b7642d1e0e35f61e5288ff59b87d275be9eaf1a5f481dcdeb6', encoding='bech32', script_type='p2wsh')
        >>> addr.address
        'bc1qaehsuffn0stxmugx3z69z9hm6gnjd9qzeqlfv92cpf5adw63x4tsfl7vwl'

        :param data: Public key, redeem script or other type of script.
        :type data: str, bytes
        :param hashed_data: Hash of a public key or script. Will be generated if 'data' parameter is provided
        :type hashed_data: str, bytes
        :param prefix: Address prefix. Use default network / script_type prefix if not provided
        :type prefix: str, bytes
        :param script_type: Type of script, i.e. p2sh or p2pkh.
        :type script_type: str
        :param witver: Witness version. Used for p2tr addresses
        :type witver: int
        :param encoding: Address encoding. Default is base58 encoding, for native segwit addresses specify bech32 encoding
        :type encoding: str
        :param witness_type: Specify 'legacy', 'segwit' or 'p2sh-segwit'. Legacy for old-style bitcoin addresses, segwit for native segwit addresses and p2sh-segwit for segwit embedded in a p2sh script. Leave empty to derive automatically from script type if possible
        :type witness_type: str
        :param network: Bitcoin, testnet, litecoin or other network
        :type network: str, Network
        :param network_overrides: Override network settings for specific prefixes, i.e.: {"prefix_address_p2sh": "32"}. Used by settings in providers.json
        :type network_overrides: dict

        """
        self.network = network
        if not (data or hashed_data):
            raise BKeyError("Please specify data (public key or script) or hashed_data argument")
        if not isinstance(network, Network):
            self.network = Network(network)
        self.data_bytes = to_bytes(data)
        self._data = None
        self.script_type = script_type
        self.encoding = encoding
        self.compressed = compressed
        self.witver = 1 if self.script_type == 'p2tr' and not witver else witver
        if witness_type is None:
            if self.script_type in ['p2wpkh', 'p2wsh']:
                witness_type = 'segwit'
            elif self.script_type in ['p2sh_p2wpkh', 'p2sh_p2wsh']:
                witness_type = 'p2sh-segwit'
            elif self.script_type == 'p2tr':
                witness_type = 'taproot'
            elif self.encoding == 'base58':
                witness_type = 'legacy'
            else:
                witness_type = 'segwit'
        self.witness_type = witness_type
        self.depth = depth
        self.change = change
        self.address_index = address_index

        if self.encoding is None:
            if (self.script_type in ['p2pkh', 'p2sh', 'multisig', 'p2pk'] or self.witness_type == 'legacy' or
                    self.witness_type == 'p2sh-segwit'):
                self.encoding = 'base58'
            else:
                self.encoding = 'bech32'
        self.hash_bytes = to_bytes(hashed_data)
        self.prefix = prefix
        self.redeemscript = b''
        if not self.hash_bytes:
            if (self.encoding == 'bech32' and self.script_type in ['p2sh', 'p2sh_multisig', 'p2tr']) or \
                    self.script_type in ['p2wsh', 'p2sh_p2wsh']:
                self.hash_bytes = hashlib.sha256(self.data_bytes).digest()
            else:
                self.hash_bytes = hash160(self.data_bytes)
        self._hashed_data = None
        if self.encoding == 'base58':
            if self.script_type is None:
                self.script_type = 'p2pkh'
            if self.witness_type == 'p2sh-segwit':
                self.redeemscript = b'\0' + varstr(self.hash_bytes)
                # overwrite hash_bytes with hash of redeemscript
                self.hash_bytes = hash160(self.redeemscript)
            if self.prefix is None:
                if self.script_type in ['p2sh', 'p2sh_p2wpkh', 'p2sh_p2wsh', 'p2sh_multisig'] or \
                        self.witness_type == 'p2sh-segwit':
                    self.prefix = self.network.prefix_address_p2sh
                else:
                    self.prefix = self.network.prefix_address
            else:
                self.prefix = to_bytes(prefix)
        elif self.encoding == 'bech32':
            if self.script_type is None:
                self.script_type = 'p2wpkh'
            if self.prefix is None:
                self.prefix = self.network.prefix_bech32
        else:
            raise BKeyError("Encoding %s not supported" % self.encoding)
        self.address = pubkeyhash_to_addr(self.hash_bytes, prefix=self.prefix, encoding=self.encoding,
                                          witver=self.witver)
        self.address_orig = None
        provider_prefix = None
        if network_overrides and 'prefix_address_p2sh' in network_overrides and self.script_type == 'p2sh':
            provider_prefix = network_overrides['prefix_address_p2sh']
        self.address_orig = self.address
        if provider_prefix:
            self.address = addr_convert(self.address, provider_prefix)

    def __repr__(self):
        return "<Address(address=%s)>" % self.address

    @property
    def hashed_data(self):
        if not self._hashed_data:
            self._hashed_data = self.hash_bytes.hex()
        return self._hashed_data

    @property
    def data(self):
        if not self._data:
            self._data = self.data_bytes.hex()
        return self._data

    def as_dict(self):
        """
        Get current Address class as dictionary. Byte values are represented by hexadecimal strings

        :return dict:
        """
        addr_dict = deepcopy(self.__dict__)
        del (addr_dict['data_bytes'])
        del (addr_dict['hash_bytes'])
        if isinstance(addr_dict['network'], Network):
            addr_dict['network'] = addr_dict['network'].name
        addr_dict['redeemscript'] = addr_dict['redeemscript'].hex()
        addr_dict['prefix'] = addr_dict['prefix']
        return addr_dict

    def as_json(self):
        """
        Get current key as json formatted string

        :return str:
        """
        adict = self.as_dict()
        return json.dumps(adict, indent=4)

    def with_prefix(self, prefix):
        """
        Convert address using another prefix

        :param prefix: Address prefix
        :type prefix: str, bytes

        :return str: Converted address
        """
        return addr_convert(self.address, prefix)


class Key(object):
    """
    Class to generate, import and convert public cryptographic key pairs used for bitcoin.

    If no key is specified when creating class a cryptographically secure Private Key is
    generated using the os.urandom() function.
    """

    @staticmethod
    def from_wif(wif, network=None):
        """
        Import private key in WIF format.

        :param wif: Private key in WIF format
        :type wif: str
        :param network: Bitcoin, testnet, litecoin or other network
        :type network: str, Network

        :return Key:
        """
        key_hex = change_base(wif, 58, 16)
        networks = network_by_value('prefix_wif', key_hex[:2])
        compressed = False
        if networks:
            if key_hex[-10:-8] == '01':
                compressed = True
            network = network or next(iter(networks), DEFAULT_NETWORK)
        else:
            raise BKeyError("Could not create key, wif format not recognised")
        return Key(wif, network, compressed, is_private=True)

    def __init__(self, import_key=None, network=None, compressed=True, password='', is_private=None, strict=True):
        """
        Initialize a Key object. Import key can be in WIF, bytes, hexstring, etc. If import_key is empty a new
        private key will be generated.

        If a private key is imported a public key will be derived. If a public is imported the private key data will
        be empty.

        Both compressed and uncompressed key version is available, the compressed boolean attribute tells if the
        original imported key was compressed or not.

        >>> k = Key('cNUpWJbC1hVJtyxyV4bVAnb4uJ7FPhr82geo1vnoA29XWkeiiCQn')
        >>> k.secret
        12127227708610754620337553985245292396444216111803695028419544944213442390363

        Can also be used to import BIP-38 password protected keys

        >>> k2 = Key('6PYM8wAnnmAK5mHYoF7zqj88y5HtK7eiPeqPdu4WnYEFkYKEEoMFEVfuDg', password='test', network='testnet')
        >>> k2.secret
        12127227708610754620337553985245292396444216111803695028419544944213442390363

        :param import_key: If specified import given private or public key. If not specified a new private key is generated.
        :type import_key: str, int, bytes, tuple
        :param network: Bitcoin, testnet, litecoin or other network
        :type network: str, Network
        :param compressed: Is key compressed or not, default is True
        :type compressed: bool
        :param password: Optional password if imported key is password protected
        :type password: str
        :param is_private: Specify if imported key is private or public. Default is None: derive from provided key
        :type is_private: bool
        :param strict: Raise BKeyError if key is invalid. Default is True. Set to False if you're parsing blockchain transactions, as some may contain invalid keys, but the transaction is/was still valid.
        :type strict: bool

        :return: Key object
        """
        self.public_hex = None
        self._public_uncompressed_hex = None
        self.public_compressed_hex = None
        self.public_byte = None
        self._public_uncompressed_byte = None
        self.public_compressed_byte = None
        self.private_byte = None
        self.private_hex = None
        self._x = None
        self._y = None
        self.x_hex = None
        self.y_hex = None
        self.secret = None
        self.compressed = compressed
        self._hash160 = None
        self.key_format = None
        self.is_private = None

        if not import_key:
            import_key = random.SystemRandom().randint(1, secp256k1_n - 1)
            self.key_format = 'decimal'
            networks_extracted = network
            if is_private is not True and is_private is not None:
                raise BKeyError("Generated keys must be private")
            self.is_private = True  # Ignore provided attribute
        else:
            try:
                kf = get_key_format(import_key, is_private=is_private)
            except BKeyError:
                if strict:
                    raise BKeyError("Unrecognised key format")
                else:
                    networks_extracted = []
            else:
                if kf['format'] == 'address':
                    raise BKeyError("Can not create Key object from address")
                self.key_format = kf["format"]
                networks_extracted = kf["networks"]
                self.is_private = is_private if is_private else kf['is_private']
                if self.is_private is None:
                    raise BKeyError("Could not determine if key is private or public")

        if network is not None:
            self.network = network
            if not isinstance(network, Network):
                self.network = Network(network)
        elif networks_extracted:
            self.network = Network(check_network_and_key(import_key, None, networks_extracted))
        else:
            self.network = Network(DEFAULT_NETWORK)

        if self.key_format == "wif_protected":
            import_key, self.compressed = self._bip38_decrypt(import_key, password, network)
            self.key_format = 'bin_compressed' if self.compressed else 'bin'
        elif password:
            raise BKeyError("Password parameter provided, but key is not a WIF protected key")

        if not self.is_private:
            self.secret = None
            if self.key_format == 'point':
                self.compressed = compressed
                self._x = import_key[0]
                self._y = import_key[1]
                self.x_bytes = self._x.to_bytes(32, 'big')
                self.y_bytes = self._y.to_bytes(32, 'big')
                self.x_hex = self.x_bytes.hex()
                self.y_hex = self.y_bytes.hex()
                prefix = '03' if self._y % 2 else '02'
                self._public_uncompressed_hex = '04' + self.x_hex + self.y_hex
                self.public_compressed_hex = prefix + self.x_hex
                self.public_hex = self.public_compressed_hex if compressed else self._public_uncompressed_hex
            else:
                pub_key = to_hexstring(import_key)
                if len(pub_key) == 130:
                    self._public_uncompressed_hex = pub_key
                    self.x_hex = pub_key[2:66]
                    self.y_hex = pub_key[66:130]
                    self._y = int(self.y_hex, 16)
                    self.compressed = False
                    prefix = '03' if self._y % 2 else '02'
                    self.public_hex = pub_key
                    self.public_compressed_hex = prefix + self.x_hex
                else:
                    self.public_hex = pub_key
                    self.x_hex = pub_key[2:66]
                    self.compressed = True
                    self._x = int(self.x_hex, 16)
                    self.public_compressed_hex = pub_key
            self.public_compressed_byte = bytes.fromhex(self.public_compressed_hex)
            if self._public_uncompressed_hex:
                self._public_uncompressed_byte = bytes.fromhex(self._public_uncompressed_hex)
            self.public_byte = self.public_compressed_byte if self.compressed else self.public_uncompressed_byte

        elif self.is_private and self.key_format == 'decimal':
            self.secret = int(import_key)
            self.private_hex = change_base(self.secret, 10, 16, 64)
            self.private_byte = bytes.fromhex(self.private_hex)
        elif self.is_private:
            if self.key_format == 'hex':
                key_hex = import_key
                key_byte = bytes.fromhex(key_hex)
            elif self.key_format == 'hex_compressed':
                key_hex = import_key[:-2]
                key_byte = bytes.fromhex(key_hex)
                self.compressed = True
            elif self.key_format == 'bin':
                key_byte = import_key
                key_hex = key_byte.hex()
            elif self.key_format == 'bin_compressed':
                key_byte = import_key
                if len(import_key) in [33, 65, 129] and import_key[-1:] == b'\1':
                    key_byte = import_key[:-1]
                key_hex = key_byte.hex()
                self.compressed = True
            elif self.is_private and self.key_format in ['wif', 'wif_compressed']:
                # Check and remove Checksum, prefix and postfix tags
                key = change_base(import_key, 58, 256)
                checksum = key[-4:]
                key = key[:-4]
                if checksum != double_sha256(key)[:4]:
                    raise BKeyError("Invalid checksum, not a valid WIF key")
                found_networks = network_by_value('prefix_wif', key[0:1].hex())
                if not len(found_networks):
                    raise BKeyError("Unrecognised WIF private key, version byte unknown. Versionbyte: %s" % key[0:1])
                self._wif = import_key
                self._wif_prefix = key[0:1]
                # if self.network.name not in found_networks:
                #     if len(found_networks) > 1:
                #         raise BKeyError("More then one network found with this versionbyte, please specify network. "
                #                         "Networks found: %s" % found_networks)
                #     else:
                #         _logger.warning("Current network %s is different from the one found in key: %s" %
                #                         (network, found_networks[0]))
                #         self.network = Network(found_networks[0])
                # A private key that ends with 0x01 must not be read as the compressed flag
                if len(key) == 34 and key[-1:] == b'\x01':
                    self.compressed = True
                    key = key[:-1]
                elif len(key) == 33:
                    self.compressed = False
                else:
                    raise BKeyError("Invalid WIF private key length")
                key_byte = key[1:]
                if not 0 < int.from_bytes(key_byte, 'big') < secp256k1_n:
                    raise BKeyError("Invalid WIF private key, not in range 1..n-1")
                key_hex = key_byte.hex()
            else:
                raise BKeyError("Unknown key format %s" % self.key_format)

            if not (key_byte or key_hex):
                raise BKeyError("Cannot format key in hex or byte format")
            self.private_hex = key_hex
            self.private_byte = key_byte
            self.secret = int(key_hex, 16)
        else:
            raise BKeyError("Cannot import key. Public key format unknown")

        if self.is_private and not (self.public_byte or self.public_hex):
            if not self.is_private:
                raise BKeyError("Private key has no known secret number")
            p = ec_point(self.secret)
            self._x = p.x
            self._y = p.y
            self.x_hex = change_base(self._x, 10, 16, 64)
            self.y_hex = change_base(self._y, 10, 16, 64)
            if self._y % 2:
                prefix = '03'
            else:
                prefix = '02'

            self.public_compressed_hex = prefix + self.x_hex
            self._public_uncompressed_hex = '04' + self.x_hex + self.y_hex
            self.public_hex = self.public_compressed_hex if self.compressed else self.public_uncompressed_hex

            self.public_compressed_byte = bytes.fromhex(self.public_compressed_hex)
            self._public_uncompressed_byte = bytes.fromhex(self._public_uncompressed_hex)
            self.public_byte = self.public_compressed_byte if self.compressed else self.public_uncompressed_byte
        self._address_obj = None
        self._wif = None
        self._wif_prefix = None

    def __repr__(self):
        return "<Key(public_hex=%s, network=%s)>" % (self.public_hex, self.network.name)

    def __str__(self):
        return self.public_hex

    def __bytes__(self):
        return self.public_byte

    def __add__(self, other):
        """
        Scalar addition over secp256k1 order of 2 key secrets or an integer scalar. Returns a new private key with
        network and compressed attributes from first key.

        :param other: Private Key or integer scalar
        :type other: Key, int

        :return: Key
        """
        if not self.is_private:
            raise BKeyError("Key addition requires a private key")
        if isinstance(other, Key):
            if not other.is_private:
                raise BKeyError("Key addition requires a private key operand")
            other_secret = other.secret
        elif isinstance(other, int) and not isinstance(other, bool):
            other_secret = other
        else:
            raise TypeError("Key addition operand must be a Key or integer")
        secret = (self.secret + other_secret) % secp256k1_n
        if not secret:
            raise BKeyError("Key addition resulted in a zero private key")
        return Key(secret, self.network, self.compressed)

    def __sub__(self, other):
        """
        Scalar subtraction over secp256k1 order of 2 key secrets or an integer scalar. Returns a new private key with
        network and compressed attributes from first key.

        :param other: Private Key or integer scalar
        :type other: Key, int

        :return: Key
        """
        if not self.is_private:
            raise BKeyError("Key subtraction requires a private key")
        if isinstance(other, Key):
            if not other.is_private:
                raise BKeyError("Key subtraction requires a private key operand")
            other_secret = other.secret
        elif isinstance(other, int) and not isinstance(other, bool):
            other_secret = other
        else:
            raise TypeError("Key subtraction operand must be a Key or integer")
        secret = (self.secret - other_secret) % secp256k1_n
        if not secret:
            raise BKeyError("Key subtraction resulted in a zero private key")
        return Key(secret, self.network, self.compressed)

    def __mul__(self, other):
        """
        Scalar multiplication over secp256k1 order of a key secret and an integer scalar or key secret. Returns a new
        private key with network and compressed attributes from this key.

        :param other: Private Key or integer scalar
        :type other: Key, int

        :return: Key
        """
        if not self.is_private:
            raise BKeyError("Key multiplication requires a private key")
        if isinstance(other, Key):
            if not other.is_private:
                raise BKeyError("Key multiplication requires a private key operand")
            other_secret = other.secret
        elif isinstance(other, int) and not isinstance(other, bool):
            other_secret = other
        else:
            raise TypeError("Key multiplication operand must be a Key or integer")
        secret = (self.secret * other_secret) % secp256k1_n
        if not secret:
            raise BKeyError("Key multiplication resulted in a zero private key")
        return Key(secret, self.network, self.compressed)

    def __rmul__(self, other):
        return self * other

    def __neg__(self):
        return self.inverse()

    def __len__(self):
        return len(self.public_byte)

    def __eq__(self, other):
        if other is None or not isinstance(other, Key):
            return False
        if self.is_private and other.is_private:
            return self.private_hex == other.private_hex
        else:
            return self.public_hex == other.public_hex

    def __hash__(self):
        if self.is_private:
            return hash(self.private_byte)
        else:
            return hash(self.public_byte)

    def __int__(self):
        if self.is_private:
            return self.secret
        else:
            return None

    def inverse(self):
        """
        Return inverse of private or public key

        :return Key:
        """
        if self.is_private:
            return Key(secp256k1_n - self.secret, network=self.network, compressed=self.compressed)
        else:
            # Inverse y in init: self._y = secp256k1_p - self._y
            return Key(('02' if self._y % 2 else '03') + self.x_hex, network=self.network, compressed=self.compressed)

    @property
    def x(self):
        if not self._x and self.x_hex:
            self._x = int(self.x_hex, 16)
        return self._x

    @property
    def y(self):
        if not self._y:
            if not self.y_hex:
                self._public_uncompressed_hex = self.public_uncompressed_hex
            self._y = int(self.y_hex, 16)
        return self._y

    @property
    def public_uncompressed_hex(self):
        if not self._public_uncompressed_hex:
            # Calculate y from x with y=x^3 + 7 function
            sign = self.public_hex[:2] == '03'
            ys = pow(self._x, 3, secp256k1_p) + 7 % secp256k1_p
            self._y = mod_sqrt(ys)
            if self._y & 1 != sign:
                self._y = secp256k1_p - self._y
            self.y_hex = change_base(self._y, 10, 16, 64)
            self._public_uncompressed_hex = '04' + self.x_hex + self.y_hex
        return self._public_uncompressed_hex

    @property
    def public_uncompressed_byte(self):
        if not self._public_uncompressed_byte:
            self._public_uncompressed_byte = bytes.fromhex(self.public_uncompressed_hex)
        return self._public_uncompressed_byte

    def hex(self):
        return self.public_hex

    def as_hex(self, private=False):
        """
        Return hex representation of private or public key

        :param private: Private or public key

        :return str:
        """
        if private:
            return self.private_byte
        else:
            return self.public_hex

    def as_bytes(self, private=False):
        """
        Return bytes representation of private or public key

        :param private: Private or public key

        :return bytes:
        """
        if private:
            return self.private_byte
        else:
            return self.public_byte

    def as_dict(self, include_private=False):
        """
        Get current Key class as dictionary. Byte values are represented by hexadecimal strings.

        :param include_private: Include private key information in dictionary
        :type include_private: bool

        :return collections.OrderedDict:
        """

        key_dict = collections.OrderedDict()
        key_dict['network'] = self.network.name
        key_dict['key_format'] = self.key_format
        key_dict['compressed'] = self.compressed
        key_dict['is_private'] = self.is_private
        if include_private:
            key_dict['private_hex'] = self.private_hex
            key_dict['secret'] = self.secret
            key_dict['wif'] = self.wif()
        key_dict['public_hex'] = self.public_hex
        key_dict['public_uncompressed_hex'] = self.public_uncompressed_hex
        key_dict['hash160'] = self.hash160.hex()
        key_dict['address'] = self.address()
        x, y = self.public_point()
        key_dict['point_x'] = x
        key_dict['point_y'] = y
        return key_dict

    def as_json(self, include_private=False):
        """
        Get current key as json formatted string

        :param include_private: Include private key information in dictionary
        :type include_private: bool

        :return str:
        """
        return json.dumps(self.as_dict(include_private=include_private), indent=4)

    @staticmethod
    def _bip38_decrypt(encrypted_privkey, password, network=DEFAULT_NETWORK):
        """
        BIP0038 non-ec-multiply decryption. Returns WIF private key.
        Based on code from https://github.com/nomorecoin/python-bip38-testing
        This method is called by Key class init function when importing BIP0038 key.

        :param encrypted_privkey: Encrypted private key using WIF protected key format
        :type encrypted_privkey: str
        :param password: Required password for decryption
        :type password: str

        :return str: Private Key WIF
        """
        priv, addresshash, compressed, _ = bip38_decrypt(encrypted_privkey, password)

        # Verify addresshash
        k = Key(priv, compressed=compressed, network=network)
        addr = k.address()
        if isinstance(addr, str):
            addr = addr.encode('utf-8')
        if double_sha256(addr)[0:4] != addresshash:
            raise BKeyError('Addresshash verification failed! Password or '
                            'specified network %s might be incorrect' % network)
        return priv, compressed

    def encrypt(self, password):
        """
        BIP0038 non-ec-multiply encryption. Returns BIP0038 encrypted private key
        Based on code from https://github.com/nomorecoin/python-bip38-testing

        >>> k = Key('cNUpWJbC1hVJtyxyV4bVAnb4uJ7FPhr82geo1vnoA29XWkeiiCQn')
        >>> k.encrypt('test')
        '6PYM8wAnnmAK5mHYoF7zqj88y5HtK7eiPeqPdu4WnYEFkYKEEoMFEVfuDg'

        :param password: Required password for encryption
        :type password: str

        :return str: BIP38 password encrypted private key
        """
        flagbyte = b'\xe0' if self.compressed else b'\xc0'
        return bip38_encrypt(self.private_hex, self.address(), password, flagbyte)

    def wif(self, prefix=None):
        """
        Get private Key in Wallet Import Format, steps:
        # Convert to Binary and add 0x80 hex
        # Calculate Double SHA256 and add as checksum to end of key

        :param prefix: Specify versionbyte prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes

        :return str: Base58Check encoded Private Key WIF
        """
        if not self.secret:
            raise BKeyError("WIF format not supported for public key")
        if prefix is None:
            versionbyte = self.network.prefix_wif
        else:
            if not isinstance(prefix, bytes):
                versionbyte = bytes.fromhex(prefix)
            else:
                versionbyte = prefix

        if self._wif and self._wif_prefix == versionbyte:
            return self._wif

        key = versionbyte + self.secret.to_bytes(32, byteorder='big')
        if self.compressed:
            key += b'\1'
        key += double_sha256(key)[:4]
        self._wif = base58encode(key)
        self._wif_prefix = versionbyte
        return self._wif

    def public(self):
        """
        Get public version of current key. Removes all private information from current key

        :return Key: Public key
        """
        key = deepcopy(self)
        key.is_private = False
        key.private_byte = None
        key.private_hex = None
        key.secret = None
        key._wif = None
        key._wif_prefix = None
        return key

    def public_point(self):
        """
        Get public key point on Elliptic curve

        :return tuple: (x, y) point
        """
        return (self.x, self.y)

    @property
    def hash160(self):
        """
        Get the public key in RIPEMD-160 + SHA256 format

        :return bytes:
        """
        if not self._hash160:
            self._hash160 = hash160(self.public_byte if self.compressed else self.public_uncompressed_byte)
        return self._hash160

    @property
    def address_obj(self):
        """
        Get address object property. Create standard address object if not defined already.

        :return Address:
        """
        if not self._address_obj:
            self.address()
        return self._address_obj

    def address(self, compressed=None, prefix=None, script_type=None, encoding=None):
        """
        Get address derived from public key

        :param compressed: Always return compressed address
        :type compressed: bool
        :param prefix: Specify versionbyte prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param script_type: Type of script, i.e. p2sh or p2pkh.
        :type script_type: str
        :param encoding: Address encoding. Default is base58 encoding, for segwit you can specify bech32 encoding
        :type encoding: str

        :return str: Base58 or Bech32 encoded address
        """
        if (self.compressed and compressed is None) or compressed:
            data = self.public_byte
            self.compressed = True
        else:
            data = self.public_uncompressed_byte
            self.compressed = False
        if encoding is None:
            if self._address_obj:
                encoding = self._address_obj.encoding
            else:
                encoding = 'base58'
        if not self.compressed and encoding == 'bech32':
            raise BKeyError("Uncompressed keys are non-standard for segwit/bech32 encoded addresses")
        if self._address_obj and script_type is None:
            script_type = self._address_obj.script_type
        if not (self._address_obj and self._address_obj.prefix == prefix and self._address_obj.encoding == encoding):
            self._address_obj = Address(data, prefix=prefix, network=self.network, script_type=script_type,
                                        encoding=encoding, compressed=compressed)
        return self._address_obj.address

    def address_uncompressed(self, prefix=None, script_type=None, encoding=None):
        """
        Get uncompressed address from the public key

        :param prefix: Specify versionbyte prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param script_type: Type of script, i.e. p2sh or p2pkh.
        :type script_type: str
        :param encoding: Address encoding. Default is base58 encoding, for segwit you can specify bech32 encoding
        :type encoding: str

        :return str: Base58 encoded address
        """
        return self.address(compressed=False, prefix=prefix, script_type=script_type, encoding=encoding)

    def sign_message(self, message, use_rfc6979=True, k=None, hash_type=SIGHASH_ALL, force_canonical=False):
        """
        Create a Signature for the provided message. Provide the message in bytes format, this method will add network specific data and will hash the message. By default, a deterministic k value will be used according to the RFC6979 standard.

        :param message: Message to be signed. Must be unhashed and in bytes format.
        :type message: bytes, hexstring
        :param use_rfc6979: Use deterministic value for k nonce to derive k from txid/message according to RFC6979 standard. Default is True. If set to False 32 random bytes are added to the RFC6979 nonce derivation as extra data, so the signature is not deterministic.
        :type use_rfc6979: bool
        :param k: Deprecated. Provide own k, only for testing. The signature is then calculated in Python and not in constant time. Providing a wrong value for k can leak your private key!
        :type k: int
        :param hash_type: Specific hash type, default is SIGHASH_ALL
        :type hash_type: int
        :param force_canonical: Ignored, signatures always have a canonical (low) s value. Kept for backward compatibility.
        :type force_canonical: bool

        :return Signature:
        """
        if not self.is_private:
            raise BKeyError("Missing private key information, can not sign message")

        network_msg = message_magic(message, self.network)
        return sign(network_msg, self, use_rfc6979, k, hash_type, prehashed=False, force_canonical=force_canonical,
                    network=self.network)

    def verify_message(self, message, signature):
        """
        Verify if provided message is signed by signature.

        :param message: Message to verify. Must be unhashed and in bytes format.
        :type message: bytes, hexstring
        :param signature: signature as Signature object
        :type signature: Signature

        :return bool:
        """

        network_msg = message_magic(message, self.network)
        return signature.verify(double_sha256(network_msg), self.public())

    def info(self):
        """
        Prints key information to standard output
        """
        print("KEY INFO")
        print(f" Network                     {self.network.name}")
        print(f" Compressed                  {self.compressed}")
        if self.secret:
            print("SECRET EXPONENT")
            print(f" Private Key (hex)              {self.private_hex}")
            print(f" Private Key (long)             {self.secret}")
            if isinstance(self, HDKey):
                print(f" Private Key (wif)              {self.wif_key()}")
            else:
                print(f" Private Key (wif)              {self.wif()}")
        else:
            print("PUBLIC KEY ONLY, NO SECRET EXPONENT")
        print("PUBLIC KEY")
        print(f" Public Key (hex)            {self.public_hex}")
        print(f" Public Key uncompr. (hex)   {self.public_uncompressed_hex}")
        print(f" Public Key Hash160          {self.hash160.hex()}")
        print(f" Address (b58)               {self.address()}")
        point_x, point_y = self.public_point()
        print(f" Point x                     {point_x}")
        print(f" Point y                     {point_y}")


def _check_extended_key(bkey, is_private):
    """
    Check a decoded BIP32 extended key and raise BKeyError if it is invalid, as listed in BIP32 test vector 5.

    :param bkey: Base58 decoded extended key, including the 4-byte checksum
    :type bkey: bytes
    :param is_private: True if the version bytes are for a private key
    :type is_private: bool

    :return None:
    """
    if len(bkey) != 82:
        raise BKeyError("Invalid extended key length")
    if double_sha256(bkey[:78])[:4] != bkey[78:]:
        raise BKeyError("Invalid extended key checksum")
    if bkey[4] == 0 and (bkey[5:9] != b'\0\0\0\0' or bkey[9:13] != b'\0\0\0\0'):
        raise BKeyError("Invalid extended key, depth 0 with non-zero parent fingerprint or child index")
    if is_private:
        if bkey[45] != 0:
            raise BKeyError("Invalid extended key, private key version without private key data")
        if not 0 < int.from_bytes(bkey[46:78], 'big') < secp256k1_n:
            raise BKeyError("Invalid extended key, private key not in range 1..n-1")
    else:
        if bkey[45] not in (2, 3):
            raise BKeyError("Invalid extended key, public key version without compressed public key")
        x = int.from_bytes(bkey[46:78], 'big')
        if x >= secp256k1_p or pow(x ** 3 + secp256k1_b, (secp256k1_p - 1) // 2, secp256k1_p) != 1:
            raise BKeyError("Invalid extended key, public key is not on the secp256k1 curve")


class HDKey(Key):
    """
    Class for Hierarchical Deterministic keys as defined in BIP0032

    Besides a private or public key a HDKey has a chain code, allowing to create
    a structure of related keys.

    The structure and key-path are defined in BIP0043 and BIP0044.
    """

    @staticmethod
    def from_seed(import_seed, key_type='bip32', network=DEFAULT_NETWORK, compressed=True,
                  encoding=None, witness_type=DEFAULT_WITNESS_TYPE, multisig=False):
        """
        Used by class init function, import key from seed

        :param import_seed: Private key seed as bytes or hexstring
        :type import_seed: str, bytes
        :param key_type: Specify type of key, default is BIP32
        :type key_type: str
        :param network: Network to use
        :type network: str, Network
        :param compressed: Is key compressed or not, default is True
        :type compressed: bool
        :param encoding: Encoding used for address, i.e.: base58 or bech32. Default is base58 or derive from witness type
        :type encoding: str
        :param witness_type: Witness type used when creating scripts: legacy, p2sh-segwit or segwit.
        :type witness_type: str
        :param multisig: Specify if this key is part of a multisig wallet, used when creating key representations such as WIF and addresses
        :type multisig: bool

        :return HDKey:
        """
        seed = to_bytes(import_seed)
        i = hmac.new(b"Bitcoin seed", seed, hashlib.sha512).digest()
        key = i[:32]
        chain = i[32:]
        key_int = int.from_bytes(key, 'big')
        if key_int >= secp256k1_n:
            raise BKeyError("Key int value cannot be greater than secp256k1_n")
        return HDKey(key=key, chain=chain, network=network, key_type=key_type, compressed=compressed,
                     encoding=encoding, witness_type=witness_type, multisig=multisig)

    @staticmethod
    def from_passphrase(passphrase, password='', network=DEFAULT_NETWORK, key_type='bip32', compressed=True,
                        encoding=None, witness_type=DEFAULT_WITNESS_TYPE, multisig=False):
        """
        Create a key from the provided Mnemonic passphrase

        :param passphrase: Mnemonic passphrase, list of words as string separated with a space character
        :type passphrase: str
        :param password: Password to protect passphrase
        :type password: str
        :param network: Network to use
        :type network: str, Network
        :param key_type: HD BIP32 or normal Private Key. Default is 'bip32'
        :type key_type: str
        :param compressed: Is key compressed or not, default is True
        :type compressed: bool
        :param encoding: Encoding used for address, i.e.: base58 or bech32. Default is base58 or derive from witness type
        :type encoding: str
        :param witness_type: Witness type used when creating scripts: legacy, p2sh-segwit or segwit.
        :type witness_type: str
        :param multisig: Specify if key is part of multisig wallet, used when creating key representations such as WIF and addreses
        :type multisig: bool

        :return HDKey:
        """
        return HDKey.from_seed(Mnemonic().to_seed(passphrase, password), network=network, key_type=key_type,
                               compressed=compressed, encoding=encoding, witness_type=witness_type, multisig=multisig)

    @staticmethod
    def from_wif(wif, network=None, compressed=True, multisig=None):
        """
        Create HDKey from BIP32 WIF

        :param wif: HDKey WIF
        :type wif: str
        :param network: Network to use as string
        :type network: str
        :param compressed: Is key compressed or not, default is True
        :type compressed: bool
        :param multisig: Specify if key is part of multisig wallet, used when creating key representations such as WIF and addresses
        :type multisig: bool

        :return HDKey:
        """
        bkey = change_base(wif, 58, 256)
        if len(bkey) != 82:
            raise BKeyError("Invalid BIP32 HDkey WIF. Length must be 82 characters")
        prefix_data = wif_prefix_search(bkey[:4].hex(), network=network, multisig=multisig)
        if not prefix_data:
            raise BKeyError("Invalid BIP32 HDkey WIF. Cannot find prefix in network definitions")
        _check_extended_key(bkey, prefix_data[0]['is_private'])

        if ord(bkey[45:46]):
            is_private = False
            key = bkey[45:78]
        else:
            is_private = True
            key = bkey[46:78]
        depth = ord(bkey[4:5])
        parent_fingerprint = bkey[5:9]
        child_index = int.from_bytes(bkey[9:13], 'big')
        chain = bkey[13:45]

        networks = list(dict.fromkeys([n['network'] for n in prefix_data]))
        if not network and networks:
            network = networks[0]
        elif network not in networks:
            raise BKeyError("Network %s not found in list of derived networks %s" % (network, networks))

        witness_type = next(iter(list(dict.fromkeys([n['witness_type'] for n in prefix_data]))), None)
        multisig = multisig or next(iter(list(dict.fromkeys([n['multisig'] for n in prefix_data]))), None)

        return HDKey(key=key, chain=chain, depth=depth, parent_fingerprint=parent_fingerprint,
                     child_index=child_index, is_private=is_private, network=network, witness_type=witness_type,
                     multisig=multisig, compressed=compressed)

    def __init__(self, import_key=None, key=None, chain=None, depth=0, parent_fingerprint=b'\0\0\0\0',
                 child_index=0, is_private=None, network=None, key_type='bip32', password='', compressed=True,
                 encoding=None, witness_type=None, multisig=False):
        """
        Hierarchical Deterministic Key class init function.

        If no import_key is specified, a key will be generated with systems cryptographically random function.
        Import key can be any format normal or HD key (extended key) accepted by get_key_format.
        If a normal key with no chain part is provided, a chain with only 32 0-bytes will be used.

        >>> private_hex = '221ff330268a9bb5549a02c801764cffbc79d5c26f4041b26293a425fd5b557c'
        >>> k = HDKey(private_hex)
        >>> k
        <HDKey(public_hex=0363c152144dcd5253c1216b733fdc6eb8a94ab2cd5caa8ead5e59ab456ff99927, wif_public=zpub6jftahH18ngZw8pNbq6arfqFD7przPySpW3jhhzQiBKYpzJxqwhBEpCk8rh9p7JQ5JrAMu1Pfq1wCXfDfZL8i9zJvxeehCTAAVTev5oZKCn, network=bitcoin)>

        :param import_key: HD Key to import in WIF format or as byte with key (32 bytes) and chain (32 bytes)
        :type import_key: str, bytes, int, tuple
        :param key: Private or public key (length 32)
        :type key: bytes
        :param chain: A chain code (length 32)
        :type chain: bytes
        :param depth: Level of depth in BIP32 key path
        :type depth: int
        :param parent_fingerprint: 4-byte fingerprint of parent
        :type parent_fingerprint: bytes
        :param child_index: Index number of child as integer
        :type child_index: int
        :param is_private: True for private, False for public key. Default is True
        :type is_private: bool
        :param network: Network name. Derived from import_key if possible
        :type network: str, Network
        :param key_type: HD BIP32 or normal Private Key. Default is 'bip32'
        :type key_type: str
        :param password: Optional password if imported key is password protected
        :type password: str
        :param compressed: Is key compressed or not, default is True
        :type compressed: bool
        :param encoding: Encoding used for address, i.e.: base58 or bech32. Default is base58 or derive from witness type
        :type encoding: str
        :param witness_type: Witness type used when creating scripts: legacy, p2sh-segwit or segwit.
        :type witness_type: str
        :param multisig: Specify if key is part of multisig wallet, used when creating key representations such as WIF and addreses
        :type multisig: bool

        :return HDKey:
        """

        script_type = None

        # if (key and not chain) or (not key and chain):
        #     raise BKeyError("Please specify both key and chain, use import_key attribute "
        #                     "or use simple Key class instead")
        if not key:
            if not import_key:
                # Generate new Master Key
                seed = os.urandom(64)
                key, chain = self._key_derivation(seed)
            # If key is 64 bytes long assume a HDKey with key and chain part
            elif isinstance(import_key, bytes) and len(import_key) == 64:
                key = import_key[:32]
                chain = import_key[32:]
            elif isinstance(import_key, Key):
                if not import_key.compressed:
                    _logger.warning("Uncompressed private keys are not standard for BIP32 keys, use at your own risk!")
                    compressed = False
                chain = chain if chain else b'\0' * 32
                if not import_key.private_byte:
                    raise BKeyError('Cannot import public Key in HDKey')
                key = import_key.private_byte
            else:
                kf = get_key_format(import_key, is_private=is_private)
                if kf['format'] == 'address':
                    raise BKeyError("Can not create HDKey object from address")
                if len(kf['script_types']) == 1:
                    script_type = kf['script_types'][0]
                if len(kf['witness_types']) == 1 and not witness_type:
                    witness_type = kf['witness_types'][0]
                if len(kf['multisig']) == 1:
                    multisig = kf['multisig'][0]
                network = Network(check_network_and_key(import_key, network, kf["networks"]))
                if kf['format'] in ['hdkey_private', 'hdkey_public']:
                    bkey = change_base(import_key, 58, 256)
                    _check_extended_key(bkey, kf['format'] == 'hdkey_private')
                    # Derive key, chain, depth, child_index and fingerprint part from extended key WIF
                    if ord(bkey[45:46]):
                        is_private = False
                        key = bkey[45:78]
                    else:
                        key = bkey[46:78]
                    depth = ord(bkey[4:5])
                    parent_fingerprint = bkey[5:9]
                    child_index = int.from_bytes(bkey[9:13], 'big')
                    chain = bkey[13:45]
                elif kf['format'] == 'mnemonic':
                    try:
                        seed = Mnemonic().to_seed(import_key, password)
                        key, chain = self._key_derivation(seed)
                        password = ''
                    except Exception as e:
                        raise BKeyError("Use HDKey.from_passphrase() method to parse a passphrase")
                elif kf['format'] == 'wif_protected':
                    key, compressed = self._bip38_decrypt(import_key, password, network.name, witness_type)
                    chain = chain if chain else b'\0' * 32
                    password = ''
                else:
                    key = import_key
                    chain = chain if chain else b'\0' * 32
                    is_private = kf['is_private']

        if witness_type is None:
            witness_type = DEFAULT_WITNESS_TYPE
        self.script_type = script_type if script_type else script_type_default(witness_type, multisig)
        if not encoding:
            encoding = get_encoding_from_witness(witness_type)

        if is_private is None:
            is_private = True
        Key.__init__(self, key, network, compressed, password, is_private)

        self.encoding = encoding
        self.witness_type = witness_type
        self.multisig = multisig

        self.chain = chain
        self.depth = depth
        self.parent_fingerprint = parent_fingerprint
        self.child_index = child_index
        self.key_type = key_type

    def __repr__(self):
        return "<HDKey(public_hex=%s, wif_public=%s, network=%s)>" % \
            (self.public_hex, self.wif_public(), self.network.name)

    def __neg__(self):
        return self.inverse()

    def inverse(self):
        """
        Return inverse of this private or public key

        :return Key:
        """
        if self.is_private:
            return HDKey(secp256k1_n - self.secret, network=self.network.name, compressed=self.compressed,
                         witness_type=self.witness_type, multisig=self.multisig, encoding=self.encoding)
        else:
            # Inverse y in init: self._y = secp256k1_p - self._y
            if not self.compressed:
                return self
            return HDKey(('02' if self._y % 2 else '03') + self.x_hex, network=self.network.name,
                         compressed=self.compressed, witness_type=self.witness_type, multisig=self.multisig,
                         encoding=self.encoding)

    def info(self):
        """
        Prints key information to standard output

        """
        super(HDKey, self).info()

        print("EXTENDED KEY")
        print(f" Key Type                    {self.key_type}")
        print(f" Chain code (hex)            {self.chain.hex()}")
        print(f" Child Index                 {self.child_index}")
        print(f" Parent Fingerprint (hex)    {self.parent_fingerprint.hex()}")
        print(f" Depth                       {self.depth}")
        print(f" Extended Public Key (wif)   {self.wif_public()}")
        print(f" Witness type                {self.witness_type}")
        print(f" Script type                 {self.script_type}")
        print(f" Multisig                    {self.multisig}")
        if self.is_private:
            print(f" Extended Private Key (wif)  {self.wif(is_private=True)}")
        print("\n")

    def as_dict(self, include_private=False):
        """
        Get the current HDKey class as a dictionary. Byte values are represented by hexadecimal strings.

        :param include_private: Include private key information in dictionary
        :type include_private: bool

        :return collections.OrderedDict:
        """

        key_dict = super(HDKey, self).as_dict()
        if include_private:
            key_dict['fingerprint'] = self.fingerprint.hex()
            key_dict['chain_code'] = self.chain.hex()
            key_dict['fingerprint_parent'] = self.parent_fingerprint.hex()
        key_dict['child_index'] = self.child_index
        key_dict['depth'] = self.depth
        key_dict['extended_wif_public'] = self.wif_public()
        if include_private:
            key_dict['extended_wif_private'] = self.wif(is_private=True)
        return key_dict

    def as_json(self, include_private=False):
        """
        Get the current key as a JSON formatted string

        :param include_private: Include private key information in dictionary
        :type include_private: bool

        :return str:
        """
        return json.dumps(self.as_dict(include_private=include_private), indent=4)

    def _key_derivation(self, seed):
        """
        Derive extended private key with key and chain part from seed

        :param seed:
        :type seed: bytes

        :return tuple: key and chain bytes
        """
        chain = hasattr(self, 'chain') and self.chain or b"Bitcoin seed"
        i = hmac.new(chain, seed, hashlib.sha512).digest()
        key = i[:32]
        chain = i[32:]
        key_int = int.from_bytes(key, 'big')
        if key_int >= secp256k1_n:
            raise BKeyError("Key cannot be greater than secp256k1_n. Try another index number.")
        return key, chain

    @property
    def fingerprint(self):
        """
        Get key fingerprint: the last for bytes of the hash160 of this key.

        :return bytes:
        """

        return self.hash160[:4]

    @staticmethod
    def _bip38_decrypt(encrypted_privkey, password, network=DEFAULT_NETWORK, witness_type=DEFAULT_WITNESS_TYPE):
        """
        BIP0038 non-ec-multiply decryption. Returns WIF private key.
        Based on code from https://github.com/nomorecoin/python-bip38-testing
        This method is called by Key class init function when importing BIP0038 key.

        :param encrypted_privkey: Encrypted private key using WIF protected key format
        :type encrypted_privkey: str
        :param password: Required password for decryption
        :type password: str

        :return str: Private Key WIF
        """
        priv, addresshash, compressed, _ = bip38_decrypt(encrypted_privkey, password)
        # compressed = True if priv[-1:] == b'\1' else False

        # Verify addresshash
        k = HDKey(priv, compressed=compressed, network=network, witness_type=witness_type)
        addr = k.address()
        if isinstance(addr, str):
            addr = addr.encode('utf-8')
        if double_sha256(addr)[0:4] != addresshash:
            raise BKeyError('Addresshash verification failed! Password or '
                            'specified network %s might be incorrect' % network)
        return priv, compressed

    def wif(self, is_private=None, child_index=None, prefix=None, witness_type=None, multisig=None):
        """
        Get Extended WIF of the current key

        >>> private_hex = '221ff330268a9bb5549a02c801764cffbc79d5c26f4041b26293a425fd5b557c'
        >>> k = HDKey(private_hex)
        >>> k.wif()
        'zpub6jftahH18ngZw8pNbq6arfqFD7przPySpW3jhhzQiBKYpzJxqwhBEpCk8rh9p7JQ5JrAMu1Pfq1wCXfDfZL8i9zJvxeehCTAAVTev5oZKCn'

        :param is_private: Return public or private key
        :type is_private: bool
        :param child_index: Change child index of output WIF key
        :type child_index: int
        :param prefix: Specify version prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param witness_type: Specify witness type, default is legacy. Use 'segwit' for segregated witness.
        :type witness_type: str
        :param multisig: Key is part of a multisignature wallet?
        :type multisig: bool

        :return str: Base58 encoded WIF key
        """

        if not witness_type:
            witness_type = DEFAULT_WITNESS_TYPE if not self.witness_type else self.witness_type
        if not multisig:
            multisig = False if not self.multisig else self.multisig

        rkey = self.private_byte or self.public_compressed_byte
        if prefix and not isinstance(prefix, bytes):
            prefix = bytes.fromhex(prefix)
        if self.is_private and is_private:
            if not prefix:
                prefix = self.network.wif_prefix(is_private=True, witness_type=witness_type, multisig=multisig)
            typebyte = b'\x00'
        else:
            if not prefix:
                prefix = self.network.wif_prefix(witness_type=witness_type, multisig=multisig)
            typebyte = b''
            if not is_private:
                rkey = self.public_byte
        if child_index:
            self.child_index = child_index
        raw = prefix + self.depth.to_bytes(1, 'big') + self.parent_fingerprint + \
              self.child_index.to_bytes(4, 'big') + self.chain + typebyte + rkey
        chk = double_sha256(raw)[:4]
        ret = raw + chk
        return change_base(ret, 256, 58, 111)

    def wif_key(self, prefix=None):
        """
        Get WIF of the Key object. Call to parent object Key.wif()

        :param prefix: Specify versionbyte prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :return str: Base58Check encoded Private Key WIF
        """
        return super(HDKey, self).wif(prefix)

    def wif_public(self, prefix=None, witness_type=None, multisig=None):
        """
        Get Extended WIF public key. Wrapper for the :func:`wif` method

        :param prefix: Specify version prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param witness_type: Specify witness type, default is legacy. Use 'segwit' for segregated witness.
        :type witness_type: str
        :param multisig: Key is part of a multisignature wallet?
        :type multisig: bool

        :return str: Base58 encoded WIF key
        """
        return self.wif(is_private=False, prefix=prefix, witness_type=witness_type, multisig=multisig)

    def wif_private(self, prefix=None, witness_type=None, multisig=None):
        """
        Get Extended WIF private key. Wrapper for the :func:`wif` method

        :param prefix: Specify version prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param witness_type: Specify witness type, default is legacy. Use 'segwit' for segregated witness.
        :type witness_type: str
        :param multisig: Key is part of a multi signature wallet?
        :type multisig: bool

        :return str: Base58 encoded WIF key
        """
        return self.wif(is_private=True, prefix=prefix, witness_type=witness_type, multisig=multisig)

    def address(self, compressed=None, prefix=None, script_type=None, encoding=None):
        """
        Get address derived from public key

        >>> wif = 'xpub661MyMwAqRbcFcXi3aM3fVdd42FGDSdufhrr5tdobiPjMrPUykFMTdaFEr7yoy1xxeifDY8kh2k4h9N77MY6rk18nfgg5rPtbFDF2YHzLfA'
        >>> k = HDKey.from_wif(wif)
        >>> k.address()
        '15CacK61qnzJKpSpx9PFiC8X1ajeQxhq8a'

        :param compressed: Always return compressed address
        :type compressed: bool
        :param prefix: Specify versionbyte prefix in hexstring or bytes. Normally doesn't need to be specified, method uses default prefix from network settings
        :type prefix: str, bytes
        :param script_type: Type of script, i.e. p2sh or p2pkh.
        :type script_type: str
        :param encoding: Address encoding. Default is base58 encoding, for segwit you can specify bech32 encoding
        :type encoding: str

        :return str: Base58 or Bech32 encoded address
        """
        if compressed is None:
            compressed = self.compressed
        if script_type is None:
            script_type = self.script_type
        if encoding is None:
            encoding = self.encoding
        return super(HDKey, self).address(compressed, prefix, script_type, encoding)

    @deprecated
    def subkey_for_path(self, path, network=None):
        """
        Determine subkey for HD Key for given path.
        Path format: m / purpose' / coin_type' / account' / change / address_index

        See BIP0044 bitcoin proposal for more explanation.

        Deprecated: function renamed to :func:`key_for_path`

        >>> wif = 'xprv9s21ZrQH143K4LvcS93AHEZh7gBiYND6zMoRiZQGL5wqbpCU2KJDY87Txuv9dduk9hAcsL76F8b5JKzDREf8EmXjbUwN1c4nR9GEx56QGg2'
        >>> k = HDKey.from_wif(wif)
        >>> k.subkey_for_path("m/44'/0'/0'/0/2")
        <HDKey(public_hex=03004331ca7f0dcdd925abc4d0800a0d4a0562a02c257fa39185c55abdfc4f0c0c, wif_public=xpub6GyQoEbMUNwu1LnbiCSaD8wLrcjyRCEQA8tNsFCH4pnvCbuWSZkSB6LUNe89YsCBTg1Ncs7vHJBjMvw2Q7siy3A4g1srAq7Lv3CtEXghv44, network=bitcoin)>

        :param path: BIP0044 key path
        :type path: str, list
        :param network: Network name.
        :type network: str

        :return HDKey: HD Key class object of subkey
        """
        return self.key_for_path(path, network)

    def key_for_path(self, path, network=None):
        """
        Determine subkey for HD Key for given path.
        Path format: m / purpose' / coin_type' / account' / change / address_index

        See BIP0044 bitcoin proposal for more explanation.

        >>> wif = 'xprv9s21ZrQH143K4LvcS93AHEZh7gBiYND6zMoRiZQGL5wqbpCU2KJDY87Txuv9dduk9hAcsL76F8b5JKzDREf8EmXjbUwN1c4nR9GEx56QGg2'
        >>> k = HDKey.from_wif(wif)
        >>> k.key_for_path("m/44'/0'/0'/0/2")
        <HDKey(public_hex=03004331ca7f0dcdd925abc4d0800a0d4a0562a02c257fa39185c55abdfc4f0c0c, wif_public=xpub6GyQoEbMUNwu1LnbiCSaD8wLrcjyRCEQA8tNsFCH4pnvCbuWSZkSB6LUNe89YsCBTg1Ncs7vHJBjMvw2Q7siy3A4g1srAq7Lv3CtEXghv44, network=bitcoin)>

        :param path: BIP0044 key path
        :type path: str, list
        :param network: Network name.
        :type network: str

        :return HDKey: HD Key class object of subkey
        """

        if isinstance(path, TYPE_TEXT):
            path = path.split("/")
        if self.key_type == 'single':
            raise BKeyError("Key derivation cannot be used for 'single' type keys")
        key = self
        first_public = False
        if path[0] == 'm':  # Use Private master key
            path = path[1:]
        elif path[0] == 'M':  # Use Public master key
            path = path[1:]
            first_public = True
        if path:
            if len(path) > 1:
                _logger.info("Path length > 1 can be slow for larger paths, use Wallet Class to generate keys paths")
            for item in path:
                if not item:
                    raise BKeyError("Could not parse path. Index is empty.")
                hardened = item[-1] in "'HhPp"
                if hardened:
                    item = item[:-1]
                index = int(item)
                if index < 0:
                    raise BKeyError("Could not parse path. Index must be a positive integer.")
                if first_public or not key.is_private:
                    if hardened:
                        raise BKeyError("Cannot derive hardened key from public key, path level %d' is hardened" %
                                        index)
                    key = key.child_public(index=index, network=network)
                    first_public = False
                else:
                    key = key.child_private(index=index, hardened=hardened, network=network)
        return key

    def public_master(self, account_id=0, purpose=None, multisig=None, witness_type=None, as_private=False):
        """
        Derives a public master key for the current HDKey. A public master key can be shared with other software
        administration tools to create readonly wallets or can be used to create multisignature wallets.

        >>> private_hex = 'b66ed9778029d32ebede042c79f448da8f7ab9efba19c63b7d3cdf6925203b71'
        >>> k = HDKey(private_hex)
        >>> pm = k.public_master()
        >>> pm.wif()
        'zpub6qN4WhSaerCBXv28QdRXwY4EvnAUbCSLCWUF5ZNSsyrupWwBRv4irjjQ6vpz5WFM7Z7zyy3eQBzijfszpvqdoiyAVLc44MsL4mVQDTwSHpT'

        :param account_id: Account ID. Leave empty for account 0
        :type account_id: int
        :param purpose: BIP standard used, i.e. 44 for default, 45 for multisig, 84 for segwit. Derived from witness_type and multisig arguments if not provided
        :type purpose: int
        :param multisig: Key is part of a multisignature wallet?
        :type multisig: bool
        :param witness_type: Specify witness type, default is legacy. Use 'segwit' or 'p2sh-segwit' for segregated witness.
        :type witness_type: str
        :param as_private: Return private key if available. Default is to return public key

        :return HDKey:
        """
        if multisig:
            self.multisig = multisig
        if witness_type:
            self.witness_type = witness_type

        path_template, purpose, _ = get_key_structure_data(self.witness_type, self.multisig, purpose)

        # Use the last hardened key as a public master root
        pm_depth = path_template.index([x for x in path_template if x[-1:] == "'"][-1]) + 1
        path = path_expand(path_template[:pm_depth], path_template, account_id=account_id, purpose=purpose,
                           witness_type=self.witness_type, network=self.network.name)
        if as_private:
            return self.key_for_path(path)
        else:
            return self.key_for_path(path).public()

    def public_master_multisig(self, account_id=0, purpose=None, witness_type=None, as_private=False):
        """
        Derives a public master key for current HDKey for use with multi signature wallets. Wrapper for the
        :func:`public_master` method.

        :param account_id: Account ID. Leave empty for account 0
        :type account_id: int
        :param purpose: BIP standard used, i.e. 44 for default, 45 for multisig, 84 for segwit.
        :type purpose: int
        :param witness_type: Specify a witness type, default is legacy. Use 'segwit' or 'p2sh-segwit' for segregated witness.
        :type witness_type: str
        :param as_private: Return a private key if available. The default is to return the public key

        :return HDKey:
        """

        return self.public_master(account_id, purpose, True, witness_type, as_private)

    def network_change(self, new_network):
        """
        Change network for current key

        :param new_network: Name of new network
        :type new_network: str

        :return bool: True
        """
        self.network = Network(new_network)
        return True

    def child_private(self, index=0, hardened=False, network=None):
        """
        Use Child Key Derivation (CDK) to derive a child private key of the current HD Key object.

        Used by :func:`key_for_path` to create key paths, for instance, to use in HD wallets. You can use this method to create your own key structures.

        This method create private child keys, use :func:`child_public` to create public child keys.

        >>> private_hex = 'd02220828cad5e0e0f25057071f4dae9bf38720913e46a596fd7eb8f83ad045d'
        >>> k = HDKey(private_hex)
        >>> ck = k.child_private(10)
        >>> ck.address()
        'bc1q5rlenzyn95pt4rur6jcnrgx5s3u6kw0nnwjrtt'
        >>> ck.depth
        1
        >>> ck.child_index
        10

        :param index: Key index number. An index of 0x80000000 or higher always gives a hardened child, as in BIP32
        :type index: int
        :param hardened: Specify if a key must be hardened (True) or normal (False)
        :type hardened: bool
        :param network: Network name.
        :type network: str

        :return HDKey: HD Key class object
        """

        if network is None:
            network = self.network.name
        if not self.is_private:
            raise BKeyError("Need a private key to create child private key")
        if hardened or index >= 0x80000000:
            index |= 0x80000000
            data = b'\0' + self.private_byte + index.to_bytes(4, 'big')
        else:
            data = self.public_byte + index.to_bytes(4, 'big')
        key, chain = self._key_derivation(data)

        key = int.from_bytes(key, 'big')
        if key >= secp256k1_n:
            raise BKeyError("Key cannot be greater than secp256k1_n. Try another index number.")
        newkey = (key + self.secret) % secp256k1_n
        if newkey == 0:
            raise BKeyError("Key cannot be zero. Try another index number.")
        newkey = int.to_bytes(newkey, 32, 'big')

        return HDKey(key=newkey, chain=chain, depth=self.depth + 1, parent_fingerprint=self.fingerprint,
                     child_index=index, witness_type=self.witness_type, multisig=self.multisig,
                     encoding=self.encoding, network=network)

    def child_public(self, index=0, network=None):
        """
        Use Child Key Derivation to derive a child public key of the current HD Key object.

        Used by :func:`key_for_path` to create key paths, for instance, to use in HD wallets. You can use this method to create your own key structures.

        This method creates public child keys, use :func:`child_private` to create private child keys.

        >>> private_hex = 'd02220828cad5e0e0f25057071f4dae9bf38720913e46a596fd7eb8f83ad045d'
        >>> k = HDKey(private_hex)
        >>> ck = k.child_public(15)
        >>> ck.address()
        'bc1qlzf2a6tskk8g6g55nsda7akmwsevasv5p4muuf'
        >>> ck.depth
        1
        >>> ck.child_index
        15

        :param index: Key index number
        :type index: int
        :param network: Network name.
        :type network: str

        :return HDKey: HD Key class object
        """
        if network is None:
            network = self.network.name
        if index >= 0x80000000:
            raise BKeyError("Cannot derive hardened key from public private key. Index must be less than 0x80000000")
        data = self.public_byte + index.to_bytes(4, 'big')
        key, chain = self._key_derivation(data)
        key = int.from_bytes(key, 'big')
        if key >= secp256k1_n:
            raise BKeyError("Key cannot be greater than secp256k1_n. Try another index number.")

        # Ki = point(IL) + Kpar. A zero tweak leaves the parent's public point unchanged.
        try:
            ki = ECPoint(*self.public_point())
            if key:
                ki += ec_point(key)
            else:
                _secp256k1_check(ki)
        except BKeyError:
            raise BKeyError("Derived public key is invalid. Try another index number.")
        secret = bytes([3 if ki.y % 2 else 2]) + ki.x.to_bytes(32, 'big')
        return HDKey(key=secret, chain=chain, depth=self.depth + 1, parent_fingerprint=self.fingerprint,
                     child_index=index, is_private=False, witness_type=self.witness_type, multisig=self.multisig,
                     encoding=self.encoding, network=network)

    def public(self):
        """
        Public version of the current private key. Strips all private information from HDKey object, returns deepcopy
        version of the current object

        :return HDKey:
        """

        hdkey = deepcopy(self)
        hdkey.is_private = False
        hdkey.secret = None
        hdkey.private_hex = None
        hdkey.private_byte = None
        hdkey.key_hex = hdkey.public_hex
        hdkey._wif = None
        hdkey._wif_prefix = None
        # hdkey.key = self.key.public()
        return hdkey

    def sign_message(self, message, use_rfc6979=True, k=None, hash_type=SIGHASH_ALL, force_canonical=False):
        """
        Create a Signature for the provided message. Provide the message in bytes format, this method will add network specific data and will hash the message. By default, a deterministic k value will be used according to the RFC6979 standard.

        :param message: Message to be signed. Must be unhashed and in bytes format.
        :type message: bytes, hexstring
        :param use_rfc6979: Use deterministic value for k nonce to derive k from txid/message according to RFC6979 standard. Default is True. If set to False 32 random bytes are added to the RFC6979 nonce derivation as extra data, so the signature is not deterministic.
        :type use_rfc6979: bool
        :param k: Deprecated. Provide own k, only for testing. The signature is then calculated in Python and not in constant time. Providing a wrong value for k can leak your private key!
        :type k: int
        :param hash_type: Specific hash type, default is SIGHASH_ALL
        :type hash_type: int
        :param force_canonical: Ignored, signatures always have a canonical (low) s value. Kept for backward compatibility.
        :type force_canonical: bool

        :return Signature:
        """
        sig = super(HDKey, self).sign_message(message, use_rfc6979, k, hash_type, force_canonical=force_canonical)
        sig.witness_type = self.witness_type
        if self.witness_type != 'legacy' and not self.compressed:
            raise BKeyError("Cannot sign segwit message with uncompressed key")
        return sig


class Signature(object):
    """
    Signature class for transactions. Used to create signatures to sign transaction and verification

    Sign a transaction hash with a private key and show DER encoded signature:

    >>> sk = HDKey('f2620684cef2b677dc2f043be8f0873b61e79b274c7e7feeb434477c082e0dc2')
    >>> txid = 'c77545c8084b6178366d4e9a06cf99a28d7b5ff94ba8bd76bbbce66ba8cdef70'
    >>> signature = sign(txid, sk)
    >>> signature.as_der_encoded().hex()
    '3045022100ae1aa67bbb68dcf960d088681fcaebed55abbe63a2e7154899ffd2cbc3c45d0302206f4267d4e67510bb3405940e904446335977a8163d340c8a28bd134866a94e4f01'

    >>> signature2 = b'IKF5khz0uiaTwl2LMnFC4ZyLHsqbYTVLMz7o1F5CN4j5Y0RLjLx8fPIYBcs1fulUl2NKnaE92QbP/w/1NGymqFo='
    >>> sig = Signature.parse_base64(signature2, sk)
    >>> sig.r
    73037165552361988254704500960942039375799082706135232334719139810058545105145

    """

    @classmethod
    def parse(cls, signature, public_key=None):
        if isinstance(signature, bytes):
            try:
                return cls.parse_bytes(signature, public_key)
            except (ValueError, BKeyError):
                try:
                    return cls.parse_base64(signature, public_key)
                except:
                    raise BKeyError("Unrecognised base64, DER encoded or bytes signature")
        elif isinstance(signature, str):
            try:
                return cls.parse_hex(signature, public_key)
            except ValueError:
                try:
                    return cls.parse_base64(signature, public_key)
                except:
                    raise BKeyError("Unrecognised base64, DER encoded or hexstring signature")
        raise BKeyError("Unrecognised base64, DER encoded, bytes of hexstring signature")

    @classmethod
    def parse_hex(cls, signature, public_key=None):
        return cls.parse_bytes(bytes.fromhex(signature), public_key)

    @staticmethod
    def parse_bytes(signature, public_key=None):
        """
        Create a signature from signature string with r and s part. Signature should be a DER encoded byte string
        of a 64 bytes string with an r and s value

        :param signature: Signature string
        :type signature: bytes
        :param public_key: Public key as HDKey or Key object or any other string accepted by HDKey object
        :type public_key: HDKey, Key, str, hexstring, bytes

        :return Signature:
        """

        der_signature = None
        hash_type = SIGHASH_ALL
        if len(signature) > 64 and signature.startswith(b'\x30'):
            der_signature = signature[:-1]
            hash_type = int.from_bytes(signature[-1:], 'big')
            signature = signature_der_decode_bytes(signature[:-1])
        if len(signature) != 64:
            raise BKeyError("Invalid signature, please provide valid DER encoded string or 64 bytes string")
        r = int.from_bytes(signature[:32], 'big')
        s = int.from_bytes(signature[32:], 'big')
        return Signature(r, s, signature=signature, der_signature=der_signature, public_key=public_key,
                         hash_type=hash_type)

    @staticmethod
    def parse_base64(signature, public_key=None):
        """
        Parse base64 encoded signature and return a Signature object.

        Extract compressed and recovery ID info from the first byte.

        :param signature: Base64 encoded signature
        :type signature: str, bytes
        :param public_key: Public key to pass to signature object
        :type public_key: HDKey, Key, str, hexstring, bytes

        :return Signature:
        """
        sig = a2b_base64(signature)
        if len(sig) != 65:
            raise KeyError("Invalid length, signature must be base64 encoded and 65 bytes long")

        first = sig[0]
        if not (27 <= first <= 42):
            raise BKeyError("First byte must be between 27 and 42")
        r = int.from_bytes(sig[1:33], 'big')
        s = int.from_bytes(sig[33:65], 'big')

        compressed = True
        witness_type = 'legacy'
        if first >= 38:
            witness_type = 'segwit'
            first -= 12
        elif first >= 35:
            witness_type = 'p2sh-segwit'
            first -= 8
        else:
            compressed = bool((first - 27) & 0x4)
        recid = (first - 27) & 0x3

        s = Signature(r, s, compressed=compressed, recid=recid, public_key=public_key, witness_type=witness_type)
        s._base64 = signature
        return s

    @staticmethod
    def create(message, private, use_rfc6979=True, k=None, hash_type=SIGHASH_ALL, prehashed=True,
               force_canonical=False, network=DEFAULT_NETWORK):
        """
        Sign a message or transaction hash and create a signature with provided private key.

        >>> k = 'b2da575054fb5daba0efde613b0b8e37159b8110e4be50f73cbe6479f6038f5b'
        >>> message = '0d12fdc4aac9eaaab9730999e0ce84c3bd5bb38dfd1f4c90c613ee177987429c'
        >>> sig = Signature.create(message, k)
        >>> sig.hex()
        '21934dde1f8b62d73359991c4ebe043cc7758118611455b97e7d8c5fd4ae99805f8cf0507436f94062635ad5ccb883f87cfd9ecb54bcff084e99ee100c21e0c1'
        >>> sig.r
        15186587944669097449478602251208188095231503054964345209048973685229045586304
        >>> sig.s
        43218737792637084485764095584496845697473864189275335601242497774821186855105

        The nonce k is derived according to RFC6979 and the s value is always canonical (low s). With coincurve the
        signature is created by libsecp256k1 in constant time. Without coincurve the ecdsa library and Python are
        used, which do not run in constant time. The private key and k are not stored in the Signature object.

        :param message: Transaction signature or transaction hash (txid). If unhashed transaction or message is provided the double_sha256 hash of message will be calculated.
        :type message: bytes, str
        :param private: Private key as HDKey or Key object, or any other string accepted by HDKey object
        :type private: HDKey, Key, str, hexstring, bytes
        :param use_rfc6979: Use deterministic value for k nonce to derive k from txid/message according to RFC6979 standard. Default is True. If set to False 32 random bytes are added to the RFC6979 nonce derivation as extra data, so the signature is not deterministic.
        :type use_rfc6979: bool
        :param k: Deprecated. Provide own k, only for testing. The signature is then calculated in Python and not in constant time. Providing a wrong value for k can leak your private key!
        :type k: int
        :param hash_type: Specific hash type, default is SIGHASH_ALL
        :type hash_type: int
        :param prehashed: Whether the message / txid provided was already prehashed with the Double SHA 256 for
        instance. Default is True if message size is 32 else False, if set to False the message will be hashed with double_sha256 by this create method.
        :type prehashed: bool
        :param force_canonical: Ignored, signatures always have a canonical (low) s value. Kept for backward compatibility.
        :type force_canonical: bool

        :return Signature:
        """
        if isinstance(message, bytes):
            message_bytes = message
            message = message.hex()
        else:
            message_bytes = bytes.fromhex(message)
        if not prehashed or len(message_bytes) != 32:
            message_bytes = double_sha256(message_bytes)
            message = message_bytes.hex()
        if not isinstance(private, (Key, HDKey)):
            private = HDKey(private)
        if not private.secret:
            raise BKeyError("Private key required to create a signature")
        pub_key = private.public()

        if k:
            _logger.warning("Signing with a provided k value is deprecated and will be removed. This signature is "
                            "calculated in Python and not in constant time.")
            r, s, recid = _sign_with_k(message_bytes, private.secret, k)
        else:
            # RFC6979 nonce, with 32 random bytes as extra data if use_rfc6979 is False (RFC6979 section 3.6)
            r, s, recid = _secp256k1_sign(message_bytes, private.secret, None if use_rfc6979 else os.urandom(32))
        return Signature(r, s, message, public_key=pub_key, hash_type=hash_type, recid=recid, network=network,
                         compressed=pub_key.compressed)

    def __init__(self, r, s, message=None, secret=None, signature=None, der_signature=None, public_key=None, k=None,
                 hash_type=SIGHASH_ALL, compressed=True, recid=0, witness_type=None, network=None):
        """
        Initialize a Signature object with provided r and r value

        >>> r = 32979225540043540145671192266052053680452913207619328973512110841045982813493
        >>> s = 12990793585889366641563976043319195006380846016310271470330687369836458989268
        >>> sig = Signature(r, s)
        >>> sig.hex()
        '48e994862e2cdb372149bad9d9894cf3a5562b4565035943efe0acc502769d351cb88752b5fe8d70d85f3541046df617f8459e991d06a7c0db13b5d4531cd6d4'

        :param r: r value of signature
        :type r: int
        :param s: s value of signature
        :type s: int
        :param message: Transaction hash or message z to sign if known
        :type message: bytes, hexstring
        :param secret: Deprecated. Private key secret number. Not used by this class and not set by :func:`create`; if provided, the private key is stored in this object.
        :type secret: int
        :param signature: r and s value of signature as string
        :type signature: str, bytes
        :param der_signature: DER encoded signature
        :type der_signature: str, bytes
        :param public_key: Provide public key P if known
        :type public_key: HDKey, Key, str, hexstring, bytes
        :param k: Deprecated. k value used for signature. Not used by this class and not set by :func:`create`; anyone who knows k and the signature can calculate the private key.
        :type k: int
        :param hash_type: Specific hash type, default is SIGHASH_ALL
        :type hash_type: int
        :param compressed: Compressed or uncompressed key. Used for message signatures
        :type compressed: bool
        :param recid: Recovery ID to indicate which of the 4 possible public points x,y combinations will be used. Used for message signatures
        :type recid: int
        :param network: Network to use
        :type network: str, Network
        """

        self.r = int(r)
        self.s = int(s)
        self.x = None
        self.y = None
        if self.r < 1 or self.r >= secp256k1_n:
            raise BKeyError('Invalid Signature: r is not a positive integer smaller than the curve order')
        elif self.s < 1 or self.s >= secp256k1_n:
            raise BKeyError('Invalid Signature: s is not a positive integer smaller than the curve order')
        self._message = None
        self.txid = self.message = message
        self.secret = None if not secret else int(secret)
        if isinstance(signature, bytes):
            self._signature = signature
            signature = signature.hex()
        else:
            self._signature = to_bytes(signature)
        if signature and len(signature) != 128:
            raise BKeyError('Invalid Signature: length must be 64 bytes')
        self._public_key = None
        self.public_key = public_key
        self.k = k
        self.hash_type = hash_type
        self.hash_type_byte = self.hash_type.to_bytes(1, 'big')
        self.der_signature = der_signature
        self.message_raw = b''
        self.compressed = compressed
        self.recid = recid
        self._base64 = None
        self.network = network
        self.witness_type = witness_type

        if not der_signature:
            self.der_signature = signature_der_encode(self.r, self.s)

        self._der_encoded = to_bytes(der_signature) + self.hash_type_byte

    def __repr__(self):
        der_sig = '' if not self._der_encoded else self._der_encoded.hex()
        return "<Signature(r=%d, s=%d, signature=%s, der_signature=%s)>" % \
            (self.r, self.s, self.hex(), der_sig)

    def __str__(self):
        return self.as_der_encoded(as_hex=True)

    def __bytes__(self):
        return self.as_der_encoded()

    # def __add__(self, other):
    #     return self.as_der_encoded() + other
    #
    # def __radd__(self, other):
    #     return other + self.as_der_encoded()

    def __len__(self):
        return len(self.as_der_encoded())

    def __eq__(self, other):
        if not other or not isinstance(other, Signature):
            return False
        return self.r == other.r and self.s == other.s

    @property
    def message(self):
        return self._message

    @message.setter
    def message(self, value):
        if value is not None:
            self._message = value
            if isinstance(value, bytes):
                self._message = value.hex()

    @property
    def public_key(self):
        """
        Return public key as HDKey object

        :return HDKey:
        """
        return self._public_key

    @public_key.setter
    def public_key(self, value):
        if value is None:
            return
        if isinstance(value, bytes):
            value = HDKey(value)
        if value.is_private:
            value = value.public()
        self.x, self.y = value.public_point()
        _secp256k1_check((self.x, self.y))
        self._public_key = value

    def hex(self):
        """
        Signature r and s value as single hexadecimal string

        :return hexstring:
        """
        return self.bytes().hex()

    def __index__(self):
        return self.bytes()

    def bytes(self):
        """
        Signature r and s value as single bytes string

        :return bytes:
        """

        if not self._signature:
            self._signature = self.r.to_bytes(32, 'big') + self.s.to_bytes(32, 'big')
        return self._signature

    def as_hex(self):
        return self.hex()

    def as_bytes(self):
        return self.bytes()

    def as_der_encoded(self, as_hex=False, include_hash_type=True):
        """
        Get DER encoded signature

        :param as_hex: Output as hexstring
        :type as_hex: bool
        :param include_hash_type: Include hash_type byte at end of signatures as used in raw scripts. Default is True
        :type include_hash_type: bool

        :return bytes:
        """
        if not self._der_encoded or len(self._der_encoded) < 2:
            self._der_encoded = signature_der_encode(self.r, self.s) + self.hash_type_byte

        if include_hash_type:
            return self._der_encoded.hex() if as_hex else self._der_encoded
        else:
            return signature_der_encode(self.r, self.s).hex() if as_hex else signature_der_encode(self.r, self.s)

    def as_base64(self):
        """
        Return the current Signature in base64 format following the bip-0137 standard, used for message signing.

        Uses this format:
        [1 byte of header data][32 bytes for r value][32 bytes for s value]

        The header byte contains information about the type of address.

        """
        if not self._base64:
            first = 27 + self._recovery_id()
            if not self.witness_type or self.witness_type == 'legacy':
                first += (4 if self.public_key.compressed else 0)
            else:
                first += ((12 if (self.public_key.witness_type == 'segwit') else 0) +
                          (8 if self.public_key.witness_type == 'p2sh-segwit' else 0))
            sig = b2a_base64(first.to_bytes(1, 'big') + self.bytes()).strip()
            self._base64 = sig.decode("utf8")
        return self._base64

    @staticmethod
    def _message_digest(message):
        """
        Return the 32 byte digest of a hex-encoded message. Hash messages of other lengths with double SHA256.
        """
        message = bytes.fromhex(message)
        return message if len(message) == 32 else double_sha256(message)

    def _recovery_id(self):
        """
        Find the recovery ID of this signature: the value which recovers this public key from the signature and the
        message hash. Works for low and high s values.

        :return int:
        """
        if not self.message or not self.public_key:
            raise BKeyError('Message hash and public key required to create base64 signature')
        message = self._message_digest(self.message)
        for recid in range(4):
            if _secp256k1_recover(message, self.r, self.s, recid) == (self.x, self.y):
                return recid
        raise BKeyError('Public key cannot be recovered from this signature and message hash')

    def as_signed_message(self, message):
        """
        Return signed message string to exchange with other entities.

        Output example:
        -----BEGIN BITCOIN SIGNED MESSAGE-----
        Bitcoin Signed Message
        -----BEGIN SIGNATURE-----
        bc1qfpv6fhe8vqwrq3ag853u5m6l635jy8dku9ysak
        H/vw2bYHTyrQrRKo+RgahP8Y3L992q6YDJZipAXYV/s6LNN9XgV7ZOpYUnhAs+W6EpLRSzk4iDA6Xfx5qj6bDM0=
        -----END BITCOIN SIGNED MESSAGE-----

        :param message: Provide original signed message. Signature object does not store message string
        :type message: str

        :return str:
        """
        if not self.public_key:
            raise KeyError('Public key is missing')
        network_name = self.public_key.network.name.upper()
        message_str = f"-----BEGIN {network_name} SIGNED MESSAGE-----\n"
        message_str += message + "\n"
        message_str += "-----BEGIN SIGNATURE-----\n"
        message_str += self.public_key.address() + "\n"
        message_str += self.as_base64() + "\n"
        message_str += f"-----END {network_name} SIGNED MESSAGE-----\n"
        return message_str

    def verify_message(self, message, address=None, network=None):
        """
        Verify if the provided message is signed with this signature. Provide address to check if address matches the
        signature.

        :param message: Message to verify. Must be unhashed and in bytes format.
        :type message: bytes, hexstring
        :param address: Address used to sign message
        :type address: Address, str
        :param network: Network used to sign message
        :type network: Network, str

        :return bool:
        """

        if network:
            self.network = network
        if not isinstance(self.network, Network):
            self.network = Network(self.network) if self.network else Network(DEFAULT_NETWORK)
        if address and not isinstance(address, Address):
            # address = Address.parse(address, network=network)
            address = Address.parse(address)
            address.witness_type = self.witness_type if self.witness_type else address.witness_type

        network_msg = message_magic(message, self.network)
        msg_hash = double_sha256(network_msg)

        # If public key is unknown, derive from message hash and signature
        if not self.public_key:
            if not address:
                raise BKeyError('Public key is unknown, please provide address to derive public key')
            # Recover public key Q = r⁻¹·(s·R – e·G)
            q = _secp256k1_recover(msg_hash, self.r, self.s, self.recid)
            if q is None:
                _logger.info("Could not recover public key from signed message")
                return False
            self.public_key = HDKey(q, witness_type=address.witness_type, compressed=self.compressed,
                                    network=self.network)

            if self.public_key.hash160 != address.hash_bytes and self.public_key.address() != address.address:
                _logger.info(f"Address mismatch when verifying signed message. Expected {address.address}")
                return False

        # If public key is known and also an address is provided, check it both match
        if (self.public_key and address and self.public_key.hash160 != address.hash_bytes and
                self.public_key.address() != address.address):
            raise BKeyError('Public key from signature and provided address do not match')

        return self.verify(msg_hash, self.public_key)

    def verify(self, message=None, public_key=None):
        """
        Verify this signature. Provide a message/txid or public_key if not already known.
        Save the message and public key after successful verification.

        >>> k = 'b2da575054fb5daba0efde613b0b8e37159b8110e4be50f73cbe6479f6038f5b'
        >>> pub_key = HDKey(k).public()
        >>> txid = '0d12fdc4aac9eaaab9730999e0ce84c3bd5bb38dfd1f4c90c613ee177987429c'
        >>> sig = '48e994862e2cdb372149bad9d9894cf3a5562b4565035943efe0acc502769d351cb88752b5fe8d70d85f3541046df617f8459e991d06a7c0db13b5d4531cd6d4'
        >>> sig = Signature.parse_hex(sig)
        >>> sig.verify(txid, pub_key)
        True

        :param message: Message to verify, for instance a Transaction hash
        :type message: bytes, hexstring
        :param public_key: Public key P
        :type public_key: HDKey, Key, str, hexstring, bytes
                
        :return bool: 
        """
        message = self.message if message is None else to_hexstring(message)
        public_key = self.public_key if public_key is None else public_key
        if not message or not public_key:
            raise BKeyError("Please provide message and public_key to verify signature")

        if isinstance(public_key, bytes):
            public_key = HDKey(public_key)
        if not _secp256k1_verify(self._message_digest(message), self.r, self.s, public_key.public_point()):
            return False

        if public_key is not self.public_key:
            self.public_key = public_key
        self.message = message
        return True


def sign(message, private, use_rfc6979=True, k=None, hash_type=SIGHASH_ALL, prehashed=True, force_canonical=True,
         network=DEFAULT_NETWORK):
    """
    Sign the transaction hash or message with the secret private key. Creates a signature object.
    
    Sign a transaction hash with a private key and show DER encoded signature

    >>> sk = HDKey('728afb86a98a0b60cc81faadaa2c12bc17d5da61b8deaf1c08fc07caf424d493')
    >>> txid = 'c77545c8084b6178366d4e9a06cf99a28d7b5ff94ba8bd76bbbce66ba8cdef70'
    >>> signature = sign(txid, sk)
    >>> signature.as_der_encoded().hex()
    '3044022039df9d8a0b4df185605c5a46eb087d499ddf98cb5ebcae6e0fd99c56152d2d730220726a3c03ac0b04e1489a1f465cb615be87dde7c4c7806195ca6b1acc2910e06901'

    :param message: Transaction signature or transaction hash. If unhashed transaction or message is provided the double_sha256 hash of message will be calculated.
    :type message: bytes, str
    :param private: Private key as HDKey or Key object, or any other string accepted by HDKey object
    :type private: HDKey, Key, str, hexstring, bytes
    :param use_rfc6979: Use deterministic value for k nonce to derive k from txid/message according to RFC6979 standard. Default is True. If set to False 32 random bytes are added to the RFC6979 nonce derivation as extra data, so the signature is not deterministic.
    :type use_rfc6979: bool
    :param k: Deprecated. Provide own k, only for testing. The signature is then calculated in Python and not in constant time. Providing a wrong value for k can leak your private key!
    :type k: int
    :param hash_type: Specific hash type, default is SIGHASH_ALL
    :type hash_type: int
    :param prehashed: Whether the message / txid provided was already prehashed with the Double SHA 256 for instance.  Default is True, if set to False the message will be hashed with double_sha256 by this create method.
    :type prehashed: bool
    :param force_canonical: Ignored, signatures always have a canonical (low) s value. Kept for backward compatibility.
    :type force_canonical: bool
    :param network: Specific network, default is DEFAULT_NETWORK
    :type network: str, Network

    :return Signature: 
    """
    return Signature.create(message, private, use_rfc6979, k, hash_type=hash_type, prehashed=prehashed,
                            force_canonical=force_canonical, network=network)


def verify(message, signature, public_key=None):
    """
    Verify the provided signature with the message / txid. If provided signature is no Signature object a new object will
    be created for verification.

    >>> k = 'b2da575054fb5daba0efde613b0b8e37159b8110e4be50f73cbe6479f6038f5b'
    >>> pub_key = HDKey(k).public()
    >>> txid = '0d12fdc4aac9eaaab9730999e0ce84c3bd5bb38dfd1f4c90c613ee177987429c'
    >>> sig = '48e994862e2cdb372149bad9d9894cf3a5562b4565035943efe0acc502769d351cb88752b5fe8d70d85f3541046df617f8459e991d06a7c0db13b5d4531cd6d4'
    >>> verify(txid, sig, pub_key)
    True

    :param message: Message / Transaction hash
    :type message: bytes, hexstring
    :param signature: signature as Signature, hexstring or bytes
    :type signature: Signature, str, bytes
    :param public_key: Public key P. If not provided it will be derived from provided Signature object or raise an error if not available
    :type public_key: HDKey, Key, str, hexstring, bytes

    :return bool: 
    """
    if not isinstance(signature, Signature):
        if not public_key:
            raise BKeyError("No public key provided, cannot verify")
        signature = Signature.parse(signature, public_key=public_key)
    return signature.verify(message, public_key)


# secp256k1 primitives. With coincurve all operations are done by libsecp256k1. Without coincurve the ecdsa library
# and Python integers are used, which do not run in constant time and are slower. Points are (x, y) tuples of
# integers, scalars are integers between 1 and secp256k1_n - 1 and message hashes are 32 bytes. _secp256k1_recover
# returns None if no public key can be recovered.
if USE_COINCURVE:
    def _coincurve_public_key(p):
        try:
            return coincurve.PublicKey.from_point(p[0], p[1])
        except (ValueError, OverflowError):
            raise BKeyError('Invalid public key, point is not on secp256k1 curve')

    def _secp256k1_check(p):
        _coincurve_public_key(p)

    def _secp256k1_mul_g(m):
        return coincurve.PublicKey.from_secret(m.to_bytes(32, 'big')).point()

    def _secp256k1_mul(p, m):
        return _coincurve_public_key(p).multiply(m.to_bytes(32, 'big')).point()

    def _secp256k1_add(p, q):
        public_keys = [_coincurve_public_key(p), _coincurve_public_key(q)]
        try:
            return coincurve.PublicKey.combine_keys(public_keys).point()
        except ValueError:
            raise BKeyError("Point addition results in the point at infinity")

    def _secp256k1_sign(message_bytes, secret, extra_entropy=None):
        nonce = DEFAULT_NONCE if extra_entropy is None else (DEFAULT_NONCE[0], extra_entropy)
        try:
            sig = coincurve.PrivateKey(secret.to_bytes(32, 'big')).sign_recoverable(message_bytes, hasher=None,
                                                                                    custom_nonce=nonce)
        except (ValueError, OverflowError):
            raise BKeyError("Invalid private key, cannot create signature")
        return int.from_bytes(sig[:32], 'big'), int.from_bytes(sig[32:64], 'big'), sig[64]

    def _secp256k1_verify(message_bytes, r, s, p):
        # libsecp256k1 only accepts low s values. Both (r, s) and (r, n - s) are valid ECDSA signatures, and
        # transactions with high s values are valid by consensus, so normalize s before verification.
        s = min(s, secp256k1_n - s)
        return _coincurve_public_key(p).verify(signature_der_encode(r, s), message_bytes, hasher=None)

    def _secp256k1_recover(message_bytes, r, s, recid):
        signature = r.to_bytes(32, 'big') + s.to_bytes(32, 'big') + bytes([recid])
        try:
            return coincurve.PublicKey.from_signature_and_message(signature, message_bytes, hasher=None).point()
        except ValueError:
            return None
else:
    _ecdsa_curve = ecdsa.SECP256k1.curve
    _ecdsa_generator = ecdsa.SECP256k1.generator

    def _secp256k1_check(p):
        x, y = p[0], p[1]
        if not (0 <= x < secp256k1_p and 0 <= y < secp256k1_p) or \
                (y * y - x ** 3 - secp256k1_a * x - secp256k1_b) % secp256k1_p:
            raise BKeyError('Invalid public key, point is not on secp256k1 curve')

    def _ecdsa_point(p):
        _secp256k1_check(p)
        return ecdsa.ellipticcurve.PointJacobi(_ecdsa_curve, p[0], p[1], 1, secp256k1_n)

    def _ecdsa_affine(point):
        if point == ecdsa.ellipticcurve.INFINITY:
            raise BKeyError("Point operation results in the point at infinity")
        return point.x(), point.y()

    def _secp256k1_mul_g(m):
        return _ecdsa_affine(_ecdsa_generator * m)

    def _secp256k1_mul(p, m):
        return _ecdsa_affine(_ecdsa_point(p) * m)

    def _secp256k1_add(p, q):
        return _ecdsa_affine(_ecdsa_point(p) + _ecdsa_point(q))

    def _secp256k1_sign(message_bytes, secret, extra_entropy=None):
        if not 0 < secret < secp256k1_n:
            raise BKeyError("Invalid private key, cannot create signature")
        k = ecdsa.rfc6979.generate_k(secp256k1_n, secret, hashlib.sha256, message_bytes,
                                     extra_entropy=extra_entropy or b'')
        return _sign_with_k(message_bytes, secret, k)

    def _secp256k1_verify(message_bytes, r, s, p):
        if not (0 < r < secp256k1_n and 0 < s < secp256k1_n):
            return False
        s_inv = pow(s, -1, secp256k1_n)
        z = int.from_bytes(message_bytes, 'big')
        point = _ecdsa_generator.mul_add(z * s_inv % secp256k1_n, _ecdsa_point(p), r * s_inv % secp256k1_n)
        if point == ecdsa.ellipticcurve.INFINITY:
            return False
        return point.x() % secp256k1_n == r

    def _secp256k1_recover(message_bytes, r, s, recid):
        if not (0 < r < secp256k1_n and 0 < s < secp256k1_n and 0 <= recid < 4):
            return None
        # Point R with x coordinate r (or r + n) and the y parity given by the recovery ID
        x = r + (recid >> 1) * secp256k1_n
        if x >= secp256k1_p:
            return None
        alpha = (x ** 3 + secp256k1_a * x + secp256k1_b) % secp256k1_p
        y = pow(alpha, (secp256k1_p + 1) // 4, secp256k1_p)  # square root modulo p, since p = 3 (mod 4)
        if y * y % secp256k1_p != alpha:
            return None
        if y % 2 != recid % 2:
            y = secp256k1_p - y
        # Q = r^-1 * (s * R - z * G)
        r_inv = pow(r, -1, secp256k1_n)
        z = int.from_bytes(message_bytes, 'big') % secp256k1_n
        point_r = ecdsa.ellipticcurve.PointJacobi(_ecdsa_curve, x, y, 1, secp256k1_n)
        point = point_r.mul_add(s * r_inv % secp256k1_n, _ecdsa_generator, -z * r_inv % secp256k1_n)
        if point == ecdsa.ellipticcurve.INFINITY:
            return None
        return point.x(), point.y()


class ECPoint(collections.namedtuple('ECPoint', ['x', 'y'])):
    """
    Point on the secp256k1 curve as an (x, y) tuple, returned by :func:`ec_point` and
    :func:`ec_point_multiplication`.

    Supports point addition, negation, subtraction and multiplication by an integer. These operations are done by
    libsecp256k1 if the coincurve library is installed and by the ecdsa library otherwise. Multiplication of a point by
    a scalar does not run in constant time, see :func:`ec_point_multiplication`. The point at infinity cannot be
    represented, an operation which results in it raises a BKeyError.
    """
    __slots__ = ()

    def __add__(self, other):
        if not isinstance(other, ECPoint):
            return NotImplemented
        return ECPoint(*_secp256k1_add(self, other))

    def __neg__(self):
        return ECPoint(self.x, secp256k1_p - self.y)

    def __sub__(self, other):
        if not isinstance(other, ECPoint):
            return NotImplemented
        return self + (-other)

    def __mul__(self, m):
        if not isinstance(m, int):
            return NotImplemented
        return ec_point_multiplication(self, m)

    __rmul__ = __mul__


def _sign_with_k(message_bytes, secret, k):
    """
    Create an ECDSA signature with nonce k. Used for the deprecated k argument of :func:`Signature.create`, and to
    create all signatures if the coincurve library is not installed.

    The modular arithmetic in this method is done in Python and does not run in constant time. The s value is
    normalized to a low s value.

    :param message_bytes: 32 byte message hash
    :type message_bytes: bytes
    :param secret: Private key secret
    :type secret: int
    :param k: Nonce
    :type k: int

    :return tuple: (r, s, recovery id)
    """
    k = int(k)
    if not 0 < k < secp256k1_n:
        raise BKeyError("Invalid k value, k must be between 1 and secp256k1_n - 1")
    rx, ry = _secp256k1_mul_g(k)
    r = rx % secp256k1_n
    z = int.from_bytes(message_bytes, 'big')
    s = pow(k, -1, secp256k1_n) * (z + r * secret) % secp256k1_n
    if not r or not s:
        raise BKeyError("Invalid k value, please use another value")
    recid = (ry & 1) | (2 if rx >= secp256k1_n else 0)
    if s > secp256k1_n // 2:
        s = secp256k1_n - s
        recid ^= 1
    return r, s, recid


def ec_point(m):
    """
    Method for elliptic curve multiplication on the secp256k1 curve. Multiply Generator point G by m

    With the coincurve library the multiplication is done by libsecp256k1 in constant time. Without coincurve the
    ecdsa library is used, which does not run in constant time.

    :param m: A scalar multiplier
    :type m: int

    :return ECPoint: Generator point G multiplied by m as (x, y) tuple
    """
    m = int(m) % secp256k1_n
    if not m:
        raise BKeyError("Multiplier m must not be a multiple of secp256k1_n")
    return ECPoint(*_secp256k1_mul_g(m))


def ec_point_multiplication(p, m, return_point=False):
    """
    Method for elliptic curve multiplication on the secp256k1 curve. Multiply point p by m

    The multiplication does not run in constant time: libsecp256k1 (secp256k1_ec_pubkey_tweak_mul) gives no such
    guarantee, and neither does the ecdsa library, which is used if coincurve is not installed. Do not use it with a
    secret multiplier if timing side channels are a concern. To multiply the generator point G by a secret, use
    :func:`ec_point`, which runs in constant time with coincurve.

    :param p: Point on SECP256k1 curve
    :type p: tuple
    :param m: A scalar multiplier
    :type m: int
    :param return_point: Not used anymore, the result is always an ECPoint, which is also an (x, y) tuple. Kept for backward compatibility.
    :type return_point: bool

    :return ECPoint: Point p multiplied by m as tuple in (x, y) format
    """
    m = int(m) % secp256k1_n
    if not m:
        raise BKeyError("Multiplier m must not be a multiple of secp256k1_n")
    return ECPoint(*_secp256k1_mul((p[0], p[1]), m))


def mod_sqrt(a):
    """
    Compute the square root of 'a' using the secp256k1 'bitcoin' curve

    Used to calculate y-coordinate if only x-coordinate from a public key point is known.
    Formula: y ** 2 == x ** 3 + 7
    
    :param a: Number to calculate square root
    :type a: int
    
    :return int: 
    """

    # Square root formula: k = (secp256k1_p - 3) // 4
    k = 28948022309329048855892746252171976963317496166410141009864396001977208667915
    return pow(a, k + 1, secp256k1_p)


def message_magic(message, network=None):
    """
    Add network magic to a message string, so "Hello world!" results in "BITCOIN Signed Message: Hello world!

    :param message: Message text
    :type message: str
    :param network: Network to use, default is Bitcoin
    :type network: Network, str

    :return str:
    """
    try:
        network_name = network.description.split(' ')[0].upper()
    except Exception:
        network_name = 'BITCOIN'

    return varstr(f'{network_name.capitalize()} Signed Message:\n') + varstr(message)


def verify_message(message, sig, address, network=None):
    """
    Verify a signed message. Prove if the owner of the provided address did sign this exact message.

    >>> message = 'this is a unittest'
    >>> sig = 'IBqszVUdhXkJnZpcoQh+EyEZicOQP0fZ2z/Rzw4Xa+YgCXtsOYSR1RvAYAeejCkEW6iQZ9e5j8AqSH2zxvshZPM='
    >>> addr = 'bc1q7wdttvkuypq3p2ww7cfzgzzs659jehhgvsfnnn'
    >>> verify_message(message, sig, addr)
    True

    :param message: Message text
    :type message: str
    :param sig: Signature
    :type sig: str, Signature
    :param address: Address to verify message
    :type address: str, Address
    :param network: Network to use, default is Bitcoin
    :type network: Network, str

    :return bool:
    """
    if not isinstance(sig, Signature):
        sig = Signature.parse(sig)
        sig.network = network
    return sig.verify_message(message, address, network)


def signed_message_parse(message_signature):
    """
    Parse Bitcoin Signed Message and split into message, address and signature part.

    Example:
    python> signed_message_parse(' -----BEGIN BITCOIN SIGNED MESSAGE-----
                          Bitcoinlib is cool!
                          -----BEGIN SIGNATURE-----
                          bc1qed0dq6a7gshfvap4j946u44kk73gs3a0d5p3sw
                          ILtL9qkUb+2nfxY3bUqfoWsVSwhMSos+DVY7p3EqmzQ6qF2gHNPvILwrsZ2AKlIqPmJjln4OKpW+d86wBn27yJw=
                          -----END BITCOIN SIGNED MESSAGE-----")
    Result:
    ('Bitcoinlib is cool!', 'bc1qed0dq6a7gshfvap4j946u44kk73gs3a0d5p3sw',
    'ILtL9qkUb+2nfxY3bUqfoWsVSwhMSos+DVY7p3EqmzQ6qF2gHNPvILwrsZ2AKlIqPmJjln4OKpW+d86wBn27yJw=', 'bitcoin')

    :param message_signature: Signed Message text
    :type message_signature: str

    :return tuple (str, str, str, str): message, base64 encoded signature, address
    """
    try:
        head, body = message_signature.split('SIGNED MESSAGE-----\n', 1)
    except ValueError:
        raise BKeyError("SIGNED MESSAGE text expected in string")

    network = head.split(' ')[-2].lower()
    message_list = body.split('-----BEGIN ', 2)
    message = message_list[0].strip()

    addr_sig_list = [r for r in message_list[1].split('\n') if r]
    addr = addr_sig_list[1].strip()
    sig_b64 = addr_sig_list[2].strip()
    return message, sig_b64, addr, network
