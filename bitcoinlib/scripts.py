# -*- coding: utf-8 -*-
#
#    BitcoinLib - Python Cryptocurrency Library
#    Scripts class - Parse, Serialize and Evaluate scripts
#    © 2022 - 2026 June - 1200 Web Development <http://1200wd.com/>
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

from io import BytesIO
from bitcoinlib.encoding import *
from bitcoinlib.main import *
from bitcoinlib.config.opcodes import *
from bitcoinlib.keys import Signature, Key


_logger = logging.getLogger(__name__)

SEQUENCE_LOCKTIME_DISABLE_FLAG = 1 << 31
SEQUENCE_LOCKTIME_TYPE_FLAG = 1 << 22
SEQUENCE_LOCKTIME_MASK = 0x0000ffff


class ScriptError(Exception):
    """
    Handle Key class Exceptions

    """
    def __init__(self, msg=''):
        self.msg = msg
        _logger.error(msg)

    def __str__(self):
        return self.msg


_DISABLED_OPCODES = frozenset((
    op.op_verif, op.op_vernotif, op.op_cat, op.op_substr, op.op_left, op.op_right, op.op_invert,
    op.op_and, op.op_or, op.op_xor, op.op_2mul, op.op_2div, op.op_mul, op.op_div, op.op_mod,
    op.op_lshift, op.op_rshift,
))


def _cast_to_bool(value):
    return any(value[:-1]) or (len(value) > 0 and value[-1] not in (0, 0x80))


def _parse_script_commands(script):
    commands = []
    pc = 0
    while pc < len(script):
        start = pc
        opcode = script[pc]
        pc += 1
        if opcode <= 75:
            size = opcode
            if len(script) - pc < size:
                raise ScriptError("Malformed script, not enough data found")
            command = script[pc:pc + size]
            pc += size
        elif opcode in (op.op_pushdata1, op.op_pushdata2, op.op_pushdata4):
            size_len = {op.op_pushdata1: 1, op.op_pushdata2: 2, op.op_pushdata4: 4}[opcode]
            if len(script) - pc < size_len:
                raise ScriptError("Malformed script, incomplete push length")
            size = int.from_bytes(script[pc:pc + size_len], 'little')
            pc += size_len
            if len(script) - pc < size:
                raise ScriptError("Malformed script, not enough data found")
            command = script[pc:pc + size]
            pc += size
        else:
            command = opcode
        commands.append((command, start, pc))
    return commands


def _get_script_types(blueprint, is_locking=None):
    # Convert blueprint to more generic format
    bp = []
    for item in blueprint:
        if isinstance(item, str) and item[:4] == 'data':
            bp.append('data')
        elif isinstance(item, int) and op.op_1 <= item <= op.op_16:
            bp.append('op_n')
        elif item == 'key' and len(bp) and bp[-1] == 'key':
            bp[-1] = 'key'
        elif item == 'signature' and len(bp) and bp[-1] == 'signature':
            bp[-1] = 'signature'
        elif isinstance(item, list):
            bp.append('redeemscript')
        else:
            bp.append(item)

    if is_locking is None:
        locktype = ['locking', 'unlocking']
    elif is_locking:
        locktype = ['locking']
    else:
        locktype = ['unlocking']

    script_types = [key for key, values in SCRIPT_TYPES.items() if values[1] == bp and values[0] in locktype]
    if len(script_types) == 1:
        return script_types

    bp_len = [int(c.split('-')[1]) for c in blueprint if isinstance(c, str) and c[:4] == 'data']
    script_types = []
    while len(bp):
        # Find all possible matches with blueprint
        matches = [(key, len(values[1]), values[2]) for key, values in SCRIPT_TYPES.items() if
                   values[1] == bp[:len(values[1])] and values[0] in locktype]
        if not matches:
            script_types.append('unknown')
            break

        # Select match with correct data length if more than 1 match is found
        match_id = 0
        for match in matches:
            data_lens = match[2]
            for i, data_len in enumerate(data_lens):
                bl = bp_len[i]
                if data_len == bl or data_len == 0:
                    match_id = matches.index(match)
                    break

        # Add script type to list, if script is p2sh embedded multisig set type to p2sh_multisig
        script_type = matches[match_id][0]
        if (script_type == 'multisig' or script_type == 'multisig_redeemscript') \
                and script_types[-1:] == ['signature_multisig']:
            script_types.pop()
            script_type = 'p2sh_multisig'
        script_types.append(script_type)
        bp = bp[matches[match_id][1]:]

    return script_types


def data_pack(data):
    """
    Add data length prefix to data string to include data in a script

    :param data: Data to be packed
    :type data: bytes

    :return bytes:
    """
    if len(data) <= 75:
        return len(data).to_bytes(1, 'big') + data
    elif 75 < len(data) <= 255:
        return b'L' + len(data).to_bytes(1, 'little') + data
    else:
        return b'M' + len(data).to_bytes(2, 'little') + data


def get_data_type(data):
    """
    Get type of data in script. Recognises signatures, keys, hashes or sequence data. Return 'other' if data is not
    recognised.

    :param data: Data part of script
    :type data: bytes

    :return str:
    """
    if isinstance(data, Key):
        return 'key_object'
    elif isinstance(data, Signature):
        return 'signature_object'
    elif isinstance(data, list):
        return 'redeemscript'
    elif data.startswith(b'\x30') and 69 <= len(data) <= 74:
        return 'signature'
    elif ((data.startswith(b'\x02') or data.startswith(b'\x03')) and len(data) == 33) or \
            (data.startswith(b'\x04') and len(data) == 65):
        return 'key'
    elif len(data) == 20 or len(data) == 32 or len(data) == 64 or 1 <= len(data) <= 4:
        return 'data-%d' % len(data)
    else:
        return 'other'


class Script(object):

    def __init__(self, commands=None, message=None, script_types='', is_locking=True, keys=None, signatures=None,
                 blueprint=None, env_data=None, public_hash=b'', sigs_required=None, redeemscript=b'',
                 hash_type=SIGHASH_ALL):
        """
        Create a Script object with specified parameters. Use parse() method to create a Script from raw hex

        >>> s = Script([op.op_2, op.op_4, op.op_add])
        >>> s
        <Script([op_2, op_4, op_add])>
        >>> s.blueprint
        [82, 84, 147]
        >>> s.evaluate()
        True

        Stack is empty now, because evaluate pops last item from stack and check if is non-zero
        >>> s.stack
        []

        >>> key1 = '5JruagvxNLXTnkksyLMfgFgf3CagJ3Ekxu5oGxpTm5mPfTAPez3'
        >>> key2 = '5JX3qAwDEEaapvLXRfbXRMSiyRgRSW9WjgxeyJQWwBugbudCwsk'
        >>> key3 = '5JjHVMwJdjPEPQhq34WMUhzLcEd4SD7HgZktEh8WHstWcCLRceV'
        >>> keylist = [Key(k) for k in [key1, key2, key3]]
        >>> redeemscript = Script(keys=keylist, sigs_required=2, script_types=['multisig'])

        :param commands: List of script language commands
        :type commands: list
        :param message: Signed message to verify, normally a transaction hash. Used to validate script
        :type message: bytes
        :param script_types: List of script_types as defined in SCRIPT_TYPES
        :type script_types: list of str
        :param is_locking: Is this a locking script (Output), otherwise unlocking (Input)
        :type is_locking: bool
        :param keys: Provide list of keys to create script
        :type keys: list of Key
        :param signatures: Provide list of signatures to create script
        :type signatures: list of Signature
        :param blueprint: Simplified version of script, normally generated by Script object
        :type blueprint: list of str
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param public_hash: Public hash of key or redeemscript used to create scripts
        :type public_hash: bytes
        :param sigs_required: Nubmer of signatures required to create multisig script
        :type sigs_required: int
        :param redeemscript: Provide redeemscript to create a new (multisig) script
        :type redeemscript: bytes, Script
        :param hash_type: Specific script hash type, default is SIGHASH_ALL
        :type hash_type: int
        """
        self.commands = commands if commands else []
        self._raw = b''
        self.stack = []
        self.message = message
        self.script_types = script_types if script_types else []
        self.is_locking = is_locking
        self.keys = keys if keys else []
        self.signatures = signatures if signatures else []
        self._blueprint = blueprint if blueprint else []
        self.env_data = {} if not env_data else env_data
        self.sigs_required = sigs_required if sigs_required else len(self.keys) if len(self.keys) else 1
        self.redeemscript_obj = None
        if isinstance(redeemscript, Script):
            self.redeemscript_obj = redeemscript
            self.redeemscript = redeemscript.as_bytes()
        else:
            self.redeemscript = redeemscript
        self.public_hash = public_hash
        self.hash_type = hash_type

        if not self.commands and self.script_types:      # and (self.keys or self.signatures or self.public_hash):
            for st in self.script_types:
                st_values = SCRIPT_TYPES[st]
                script_template = st_values[1]
                self.is_locking = True if st_values[0] == 'locking' else False
                sig_n_and_m = [len(self.keys), self.sigs_required]
                for tc in script_template:
                    command = [tc]
                    if tc == 'data':
                        command = [self.public_hash] if self.public_hash else []
                    elif tc == 'signature':
                        command = self.signatures
                    elif tc == 'key':
                        command = self.keys
                    elif tc == 'op_n':
                        command = [sig_n_and_m.pop() + 80]
                    elif tc == 'redeemscript':
                        command = [self.redeemscript]
                    elif tc in self.env_data:
                        command = [env_data[tc]]
                    if not command or command == [b'']:
                        raise ScriptError("Cannot create script, please supply %s" % (tc if tc != 'data' else
                                          'public key hash'))
                    self.commands += command
        if not (self.keys and self.signatures and self._blueprint):
            self._blueprint = []
            for c in self.commands:
                if isinstance(c, int):
                    self._blueprint.append(c)
                else:
                    data_type = get_data_type(c)
                    if data_type in ['key', 'signature', 'key_object', 'signature_object']:
                        if data_type == 'key_object':
                            data_type = 'key'
                        elif data_type == 'signature_object':
                            data_type = 'signature'
                        self._blueprint.append(data_type)
                    else:
                        self._blueprint.append('data-%d' % len(c))

    @classmethod
    def parse(cls, script, message=None, env_data=None, is_locking=None, strict=True, _level=0):
        """
        Parse raw script and return Script object. Extracts script commands, keys, signatures and other data.

        Wrapper for the :func:`parse_bytesio` method. Convert hexadecimal string or bytes script to BytesIO.

        >>> Script.parse('76a914af8e14a2cecd715c363b3a72b55b59a31e2acac988ac')
        <Script([op_dup, op_hash160, data-20, op_equalverify, op_checksig])>

        :param script: Raw script to parse in bytes, BytesIO or hexadecimal string format
        :type script: BytesIO, bytes, str
        :param message: Signed message to verify, normally a transaction hash
        :type message: bytes
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param is_locking: Is this a locking script or not, use None if not known and derive from script.
        :param is_locking: bool, None
        :param strict: Raise exception when script is malformed, incomplete or not understood. Default is True
        :type strict: bool
        :param _level: Internal argument used to avoid recursive depth
        :type _level: int

        :return Script:
        """
        data_length = None
        if isinstance(script, bytes):
            data_length = len(script)
            script = BytesIO(script)
        elif isinstance(script, str):
            data_length = len(script) // 2
            script = BytesIO(bytes.fromhex(script))
        return cls.parse_bytesio(script, message, env_data, data_length, is_locking, strict, _level)

    @classmethod
    def parse_bytesio(cls, script, message=None, env_data=None, data_length=0, is_locking=None, strict=True, _level=0):
        """
        Parse raw script and return Script object. Extracts script commands, keys, signatures and other data.

        :param script: Raw script to parse in bytes, BytesIO or hexadecimal string format
        :type script: BytesIO
        :param message: Signed message to verify, normally a transaction hash
        :type message: bytes
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param data_length: Length of script data if known. Supply if you can to increase efficiency and lower change of incorrect parsing
        :type data_length: int
        :param is_locking: Is this a locking script or not, use None if not known and derive from script.
        :param is_locking: bool, None
        :param strict: Raise exception when script is malformed, incomplete or not understood. Default is True
        :type strict: bool
        :param _level: Internal argument used to avoid recursive depth
        :type _level: int

        :return Script:
        """
        commands = []
        signatures = []
        keys = []
        blueprint = []
        redeemscript = b''
        redeemscript_obj = None
        sigs_required = None
        # hash_type = SIGHASH_ALL  # todo: check
        hash_type = None
        if not env_data:
            env_data = {}

        chb = script.read(1)
        ch = int.from_bytes(chb, 'big')
        data = None
        if is_locking:
            # A locking script is never a bare signature or key, skip guessing below. Otherwise for instance an
            # OP_RETURN with 62 bytes of data, which is 64 bytes long, is mistaken for a Schnorr signature.
            data_length = 0
        elif chb == b'\x30' and 69 <= data_length <= 74:
            data = chb + script.read(data_length - 1)
        elif ((chb == b'\x02' or chb == b'\x03') and data_length == 33) or \
                (chb == b'\x04' and data_length == 65):
            data = chb + script.read(data_length - 1)
        elif data_length == 64:
            data = chb + script.read(data_length - 1)
        else:
            data_length = 0

        while chb and script:
            if data:
                data_type = get_data_type(data)
                commands.append(data)
                if data_type == 'signature':
                    try:
                        sig = Signature.parse_bytes(data)
                        signatures.append(sig)
                        hash_type = sig.hash_type
                        blueprint.append('signature')
                    except Exception as e:
                        if strict:
                            raise ScriptError(str(e))
                        else:
                            _logger.warning(str(e))
                elif data_type == 'signature_object':
                    signatures.append(data)
                    hash_type = data.hash_type
                    blueprint.append('signature')
                elif data_type == 'key':
                    keys.append(Key(data))
                    blueprint.append('key')
                elif data_type == 'key_object':
                    keys.append(data)
                    blueprint.append('key')
                elif data_type[:4] == 'data':
                    # FIXME: This is arbitrary
                    blueprint.append('data-%d' % len(data))
                elif len(commands) >= 2 and commands[-2] == op.op_return:
                    blueprint.append('data-%d' % len(data))
                else:
                    # FIXME: Only parse sub-scripts if script is expected
                    try:
                        if _level >= 1:
                            blueprint.append('data-%d' % len(data))
                        else:
                            s2 = Script.parse_bytes(data, _level=_level+1, strict=strict)
                            commands.pop()
                            commands += [s2.commands]
                            blueprint += [s2.blueprint]
                            keys += s2.keys
                            signatures += s2.signatures
                            redeemscript_obj = s2
                            redeemscript = s2.as_bytes()
                            sigs_required = s2.sigs_required
                    except (ScriptError, IndexError):
                        blueprint.append('data-%d' % len(data))
                data = None
                data_length = 0
            else:  # Other opcode
                if 1 <= ch <= 75:  # Data`
                    data_length = ch
                elif ch == op.op_pushdata1:
                    data_length = int.from_bytes(script.read(1), 'little')
                elif ch == op.op_pushdata2:
                    data_length = int.from_bytes(script.read(2), 'little')
                if data_length:
                    data = script.read(data_length)
                    if len(data) != data_length:
                        msg = "Malformed script, not enough data found"
                        if strict:
                            raise ScriptError(msg)
                        else:
                            chb = b''
                            _logger.warning(msg)
                    continue

                commands.append(ch)
                blueprint.append(ch)

            chb = script.read(1)
            ch = int.from_bytes(chb, 'big')

        if len(commands) == 1 and isinstance(commands[0], list):
            commands = commands[0]
        if len(blueprint) == 1 and isinstance(blueprint[0], list):
            blueprint = blueprint[0]
        s = cls(commands, message, keys=keys, signatures=signatures, blueprint=blueprint, env_data=env_data,
                hash_type=hash_type)
        script.seek(0)
        s._raw = script.read()

        s.script_types = _get_script_types(blueprint, is_locking=is_locking)
        if 'unknown' in s.script_types:
            s.script_types = ['unknown']

        # Extract extra information from script data
        for st in s.script_types[:1]:
            if st == 'multisig':
                redeemscript_obj = s
                s.redeemscript = s.as_bytes()
                s.sigs_required = s.commands[0] - 80
                if s.sigs_required > len(keys):
                    raise ScriptError("Number of signatures required (%d) is higher then number of keys (%d)" %
                                      (s.sigs_required, len(keys)))
                if len(s.keys) != s.commands[-2] - 80:
                    raise ScriptError("%d keys found but %d keys expected" %
                                      (len(s.keys), s.commands[-2] - 80))
            elif st in ['p2wpkh', 'p2wsh', 'p2sh', 'p2tr', 'p2sh_p2wpkh', 'p2sh_p2wsh'] and len(s.commands) > 1:
                s.public_hash = s.commands[1]
            elif st == 'p2tr_unlock':
                s.public_hash = s.commands[0]
            elif st == 'p2pkh' and len(s.commands) > 2:
                s.public_hash = s.commands[2]
        s.redeemscript = redeemscript if redeemscript else s.redeemscript
        s.redeemscript_obj = redeemscript_obj
        if s.redeemscript and 'redeemscript' not in s.env_data:
            s.env_data['redeemscript'] = s.redeemscript

        s.sigs_required = sigs_required if sigs_required else s.sigs_required

        return s

    @classmethod
    def parse_hex(cls, script, message=None, env_data=None, is_locking=None, strict=True, _level=0):
        """
        Parse raw script and return Script object. Extracts script commands, keys, signatures and other data.

        Wrapper for the :func:`parse_bytesio` method. Convert hexadecimal string script to BytesIO.

        >>> Script.parse_hex('76a914af8e14a2cecd715c363b3a72b55b59a31e2acac988ac')
        <Script([op_dup, op_hash160, data-20, op_equalverify, op_checksig])>

        :param script: Raw script to parse in hexadecimal string format
        :type script: str
        :param message: Signed message to verify, normally a transaction hash
        :type message: bytes
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param is_locking: Is this a locking script or not, use None if not known and derive from script.
        :param is_locking: bool, None
        :param strict: Raise exception when script is malformed, incomplete or not understood. Default is True
        :type strict: bool
        :param _level: Internal argument used to avoid recursive depth
        :type _level: int

        :return Script:
        """
        data_length = len(script) // 2
        return cls.parse_bytesio(BytesIO(bytes.fromhex(script)), message, env_data, data_length, is_locking, strict,
                                 _level)

    @classmethod
    def parse_bytes(cls, script, message=None, env_data=None, is_locking=None, strict=True, _level=0):
        """
        Parse raw script and return Script object. Extracts script commands, keys, signatures and other data.

        Wrapper for the :func:`parse_bytesio` method. Convert bytes script to BytesIO.

        :param script: Raw script to parse in bytes format
        :type script: bytes
        :param message: Signed message to verify, normally a transaction hash
        :type message: bytes
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param is_locking: Is this a locking script or not, use None if not known and derive from script.
        :param is_locking: bool, None
        :param strict: Raise exception when script is malformed or incomplete
        :type strict: bool
        :param _level: Internal argument used to avoid recursive depth
        :type _level: int

        :return Script:
        """
        data_length = len(script)
        return cls.parse_bytesio(BytesIO(script), message, env_data, data_length, is_locking, strict, _level)

    @classmethod
    def parse_str(cls, script, message=None, env_data=None, is_locking=None, strict=True, _level=0):
        """
        Parse script in string format and return Script object.
        Extracts script commands, keys, signatures and other data.

        >>> s = Script.parse_str("1 98 OP_ADD 99 OP_EQUAL")
        >>> s
        <Script([data-1, data-1, op_add, data-1, op_equal])>
        >>> s.evaluate()
        True

        :param script: Raw script to parse in bytes format
        :type script: str
        :param message: Signed message to verify, normally a transaction hash
        :type message: bytes
        :param env_data: Dictionary with extra information needed to verify script. Such as 'redeemscript' for multisignature scripts and 'blockcount' for time locked scripts
        :type env_data: dict
        :param is_locking: Is this a locking script or not, use None if not known and derive from script.
        :param is_locking: bool, None
        :param strict: Raise exception when script is malformed or incomplete
        :type strict: bool
        :param _level: Internal argument used to avoid recursive depth
        :type _level: int

        :return Script:
        """
        items = script.split(' ')
        s_items = []
        for item in items:
            if item.isdigit():
                ival = int(item)
                if 0 < ival <= 16:
                    s_items.append(ival.to_bytes(1, 'big'))
                else:
                    s_items.append(encode_num(ival) if ival else b'\0')
            elif item.startswith('OP_'):
                s_items.append(getattr(op, item.lower(), 'unknown-command-%s' % item))
            else:
                s_items.append(bytes.fromhex(item))
        return cls(s_items, message, env_data, is_locking=is_locking)

    def __repr__(self):
        s_items = self.view(blueprint=True, as_list=True)
        return '<Script([' + ', '.join(s_items).lower() + '])>'

    def __str__(self):
        return self.view(blueprint=True)

    def __add__(self, other):
        self._raw = self.as_bytes() + other.as_bytes()
        self.commands += other.commands
        if other.message and not self.message:
            self.message = other.message
        self.is_locking = None
        self.keys += other.keys
        self.signatures += other.signatures
        self._blueprint += other._blueprint
        self.script_types = _get_script_types(self._blueprint)
        if other.env_data and not self.env_data:
            self.env_data = other.env_data
        if other.redeemscript and not self.redeemscript:
            self.redeemscript = other.redeemscript
        return self

    def __bool__(self):
        return bool(self.commands)

    def __hash__(self):
        return hash160(self.as_bytes())

    @property
    def blueprint(self):
        return self._blueprint

    @property
    @deprecated
    def raw(self):
        if not self._raw:
            self._raw = self.serialize()
        return self._raw

    def as_bytes(self):
        if not self._raw:
            self._raw = self.serialize()
        return self._raw

    def as_hex(self):
        if not self._raw:
            self._raw = self.serialize()
        return self._raw.hex()

    def serialize(self):
        """
        Serialize script. Return all commands and data as bytes

        >>> s = Script.parse_hex('76a914af8e14a2cecd715c363b3a72b55b59a31e2acac988ac')
        >>> s.serialize().hex()
        '76a914af8e14a2cecd715c363b3a72b55b59a31e2acac988ac'

        :return bytes:
        """
        raw = b''
        for cmd in self.commands:
            if isinstance(cmd, int):
                raw += bytes([cmd])
            else:
                raw += data_pack(bytes(cmd))
        self._raw = raw
        return raw

    def serialize_list(self):
        """
        Serialize script and return commands and data as list

        >>> s = Script.parse_hex('76a9')
        >>> s.serialize_list()
        [b'v', b'\\xa9']

        :return list of bytes:
        """
        clist = []
        for cmd in self.commands:
            if isinstance(cmd, int):
                clist.append(bytes([cmd]))
            else:
                clist.append(bytes(cmd))
        return clist

    def view(self, blueprint=False, as_list=False, op_code_numbers=False, show_small_data_as_int=True):
        """
        View script as string in human-readable format.

        :param blueprint: Show blueprint only, without detailed data.
        :type blueprint: bool
        :param as_list: Show script as list
        :type as_list: bool
        :param op_code_numbers: Show opcodes as numbers instead of string.
        :type op_code_numbers: bool
        :param show_1_byte_data_as_int: Show 1 byte data objects as integers.
        :type show_1_byte_data_as_int: bool

        :return str:
        """
        s_items = []
        i = 0
        for command in self.commands:
            if isinstance(command, int):
                if op_code_numbers:
                    s_items.append(command)
                else:
                    s_items.append(opcodenames.get(command, 'unknown-op-%s' % command))
            elif isinstance(command, list):
                s_items.append('redeemscript')
            else:
                if blueprint:
                    if self.blueprint and len(self.blueprint) >= i:
                        s_items.append(self.blueprint[i])
                    else:
                        s_items.append('data-%d' % len(command))
                else:
                    if len(command) <= 3 and show_small_data_as_int:
                        s_items.append(decode_num(command))
                    else:
                        s_items.append(command.hex())
            i += 1

        return s_items if as_list else ' '.join(str(i) for i in s_items)

    def evaluate(self, message=None, env_data=None, trace=False, initial_stack=None):
        """
        Evaluate script, run all commands and check if it is valid

        >>> s = Script([op.op_2, op.op_4, op.op_add])
        >>> s
        <Script([op_2, op_4, op_add])>
        >>> s.blueprint
        [82, 84, 147]
        >>> s.evaluate()
        True

        >>> lock_script = bytes.fromhex('76a914f9cc73824051cc82d64a716c836c54467a21e22c88ac')
        >>> unlock_script = bytes.fromhex('483045022100ba2ec7c40257b3d22864c9558738eea4d8771ab97888368124e176fdd6d7cd8602200f47c8d0c437df1ea8f9819d344e05b9c93e38e88df1fc46abb6194506c50ce1012103e481f20561573cfd800e64efda61405917cb29e4bd20bed168c52b674937f535')
        >>> s = Script.parse_bytes(unlock_script + lock_script)
        >>> transaction_hash = bytes.fromhex('12824db63e7856d00ee5e109fd1c26ac8a6a015858c26f4b336274f6b52da1c3')
        >>> s.evaluate(message=transaction_hash)
        True

        :param message: Signed message to verify, normally a transaction hash. Leave empty to use Script.message. If supplied Script.message will be ignored.
        :type message: bytes
        :param env_data: Extra verification data. CHECKSEQUENCEVERIFY uses 'sequence' (input nSequence) and 'version'
        (transaction version); CHECKLOCKTIMEVERIFY uses 'sequence' and 'locktime'; multisig uses 'redeemscript'.
        Signature checks may use 'transaction', 'input_index', and 'witness_type' ('legacy', 'segwit', or
        'p2sh-segwit'). SegWit v0 also requires 'amount'; zero is valid. Evaluate one script at a time and pass the
        prior main stack with initial_stack when needed. This method is not a complete consensus verifier. CSV compares
        relative-lock fields only and does not check transaction input maturity.
        :type env_data: dict()
        :param trace: Write trace information to stdout
        :type trace: bool
        :param initial_stack: Initial main-stack values for evaluating a single script with an existing unlocking stack.
        :type initial_stack: list of bytes

        :return bool: Valid or not valid
        """
        self.message = self.message if message is None else message
        self.env_data = self.env_data if env_data is None else env_data
        self.stack = Stack(initial_stack if initial_stack is not None else [])
        try:
            script_bytes = self.as_bytes()
            commands = _parse_script_commands(script_bytes)
        except Exception as error:
            _logger.warning("Could not parse script for evaluation: %s" % error)
            return False
        code_separator_in_script = any(isinstance(command, int) and command == op.op_codeseparator
                                       for command, _, _ in commands)
        transaction = self.env_data.get('transaction') if self.env_data else None
        last_separator_end = 0

        def signature_message(signature, signatures):
            if not hasattr(signature, 'hash_type'):
                raise ScriptError("Could not read signature hash type")
            input_index = self.env_data.get('input_index')
            witness_type = self.env_data.get('witness_type')
            if type(input_index) is not int or witness_type not in ('legacy', 'segwit', 'p2sh-segwit'):
                raise ScriptError("Transaction, input_index, and witness_type are required for signature checks")
            script_code = script_bytes[last_separator_end:]
            if witness_type in ('segwit', 'p2sh-segwit'):
                if 'amount' not in self.env_data:
                    raise ScriptError("SegWit v0 signature checks require the spent-output amount")
                return transaction.signature_hash(input_index, signature.hash_type, witness_type,
                                                  script_code=script_code, value=self.env_data['amount'])
            return transaction.signature_hash(input_index, signature.hash_type, witness_type,
                                              script_code=script_code, signatures=signatures)

        while len(commands):
            command, _, command_end = commands.pop(0)
            if trace:
                print("----------")
                print("Stack:")
                for i in self.stack:
                    item = i.hex()
                    item += f" ({decode_num(i)})" if len(i) <= 3 else ""
                    print(f"- {item}")
                if isinstance(command, int):
                    cmd = opcodenames.get(command, 'unknown-op-%s' % command)
                else:
                    cmd = command.hex()
                    if len(command) < 4:
                        cmd += f" ({decode_num(command)})"
                print(f"Command: {cmd}\n")
            if isinstance(command, int):
                if command in _DISABLED_OPCODES:
                    return False
                if command == op.op_codeseparator:
                    last_separator_end = command_end
                elif command == op.op_0:  # OP_0
                    self.stack.append(encode_num(0))
                elif command == op.op_1negate:  # OP_1NEGATE
                    self.stack.append(encode_num(-1))
                elif op.op_1 <= command <= op.op_16:   # OP_1 to OP_16
                    self.stack.append(encode_num(command-80))
                elif command == op.op_if or command == op.op_notif:
                    method = opcodenames[command].lower()
                    method = getattr(self.stack, method)
                    try:
                        res = method(commands)
                    except Exception as e:
                        _logger.warning("Stack evaluate error: %s" % e)
                        return False
                    if not res:
                        return False
                elif command in (op.op_else, op.op_endif):
                    return False
                else:
                    method_name = opcodenames[command].lower()
                    if method_name not in dir(self.stack):
                        raise ScriptError("Method %s not found" % method_name)
                    try:
                        method = getattr(self.stack, method_name)
                        if method_name == 'op_checksig' or method_name == 'op_checksigverify':
                            if code_separator_in_script and transaction is None:
                                return False
                            res = method(signature_message if transaction is not None else self.message)
                        elif method_name == 'op_checkmultisig':
                            if code_separator_in_script and transaction is None:
                                return False
                            if not method(signature_message if transaction is not None else self.message,
                                          self.env_data):
                                return False
                            res = self.stack.op_verify()
                            self.stack.append(self.env_data['redeemscript'])
                        elif method_name == 'op_checkmultisigverify':
                            if code_separator_in_script and transaction is None:
                                return False
                            res = method(signature_message if transaction is not None else self.message,
                                         self.env_data)
                            self.stack.append(self.env_data['redeemscript'])
                        elif method_name == 'op_checklocktimeverify':
                            res = self.stack.op_checklocktimeverify(
                                self.env_data['sequence'], self.env_data.get('locktime'))
                        elif method_name == 'op_checksequenceverify':
                            res = self.stack.op_checksequenceverify(
                                self.env_data.get('sequence'), self.env_data.get('version'))
                        else:
                            res = method()
                        if res is False:
                            return False
                    except Exception as e:
                        _logger.warning("Stack evaluate error: %s" % e)
                        return False
            else:
                self.stack.append(command)
            if len(self.stack) + len(self.stack.altstack) > 1000:
                return False

        if len(self.stack) == 0:
            return False
        return _cast_to_bool(self.stack.pop())


class Stack(list):
    """
    The Stack object is a child of the Python list object with extra operational (OP) methods. The operations as
    used in the Script language can be used to manipulate the stack / list.

    For documentation of the op-methods you could check https://en.bitcoin.it/wiki/Script
    """

    def __init__(self, iterable=()):
        super().__init__(iterable)
        self.altstack = []

    @classmethod
    def from_ints(cls, list_ints):
        """
        Create a Stack item with a list of integers.

        >>> Stack.from_ints([1, 2])
        [b'\\x01', b'\\x02']

        :param list_ints:
        :return:
        """
        return Stack([encode_num(n) for n in list_ints])

    def as_ints(self):
        """
        Return the Stack as list of integers

        >>> st = Stack.from_ints([1, 2])
        >>> st.as_ints()
        [1, 2]

        :return list of int:
        """
        # This converts data to integers as well, which might be no always useful
        return Stack([decode_num(x) for x in self])

    def pop_as_number(self):
        """
        Pop the latest item from the list and decode as number

        >>> st = Stack.from_ints([1, 2])
        >>> st.pop_as_number()
        2

        :return int:
        """
        return decode_num(self.pop())

    def is_arithmetic(self, items=1):
        """
        Check if top stack item is or last stock are arithmetic and has no more than 4 bytes

        :return bool:
        """
        if len(self) < items:
            raise IndexError("Not enough items in list to run operation. Items %d, expected %d" % (len(self), items))
        for i in self[-items:]:
            if len(i) > 4:
                return False
        return True

    def op_ver(self):
        """Fail for the reserved OP_VER opcode in legacy and witness v0 scripts."""
        return False

    def op_reserved(self):
        return False

    def op_reserved1(self):
        return False

    def op_reserved2(self):
        return False

    def op_invalidopcode(self):
        return False

    def op_if(self, commands):
        if not self:
            return False
        condition = _cast_to_bool(self.pop())
        branches = [(True, [])]
        found = False
        num_endifs_needed = 1
        while len(commands) > 0:
            item = commands.pop(0)
            command = item[0] if isinstance(item, tuple) and len(item) == 3 else item
            if isinstance(command, int) and command in _DISABLED_OPCODES:
                return False
            if command in (op.op_if, op.op_notif):
                num_endifs_needed += 1
                branches[-1][1].append(item)
            elif command == op.op_else:
                if num_endifs_needed == 1:
                    branches.append((not branches[-1][0], []))
                else:
                    branches[-1][1].append(item)
            elif command == op.op_endif:
                if num_endifs_needed == 1:
                    found = True
                    break
                else:
                    num_endifs_needed -= 1
                    branches[-1][1].append(item)
            else:
                branches[-1][1].append(item)
        if not found:
            return False
        selected_commands = []
        for branch_condition, branch_commands in branches:
            if branch_condition == condition:
                selected_commands.extend(branch_commands)
        commands[:0] = selected_commands
        return True

    def op_notif(self, commands):
        if not self:
            return False
        self.append(b'' if _cast_to_bool(self.pop()) else b'\1')
        return self.op_if(commands)

    def op_nop(self):
        return True

    def op_toaltstack(self):
        if not self:
            return False
        self.altstack.append(self.pop())
        return True

    def op_fromaltstack(self):
        if not self.altstack:
            return False
        self.append(self.altstack.pop())
        return True

    def op_verify(self):
        return _cast_to_bool(self.pop())

    @staticmethod
    def op_return():
        return False

    def op_2drop(self):
        self.pop()
        self.pop()
        return True

    def op_2dup(self):
        if len(self) < 2:
            raise ValueError("Stack op_2dup method requires minimum of 2 stack items")
        self.extend(self[-2:])
        return True

    def op_3dup(self):
        if len(self) < 3:
            raise ValueError("Stack op_3dup method requires minimum of 3 stack items")
        self.extend(self[-3:])
        return True

    def op_2over(self):
        if len(self) < 4:
            raise ValueError("Stack op_2over method requires minimum of 4 stack items")
        self.extend(self[-4:-2])
        return True

    def op_2rot(self):
        self.extend([self.pop(-6), self.pop(-5)])
        return True

    def op_2swap(self):
        if len(self) < 4:
            raise IndexError("Stack op_2swap method requires minimum of 4 stack items")
        self.extend([self.pop(-4), self.pop(-3)])
        return True

    def op_ifdup(self):
        if not len(self):
            raise ValueError("Stack op_ifdup method requires minimum of 1 stack item")
        if _cast_to_bool(self[-1]):
            self.append(self[-1])
        return True

    def op_depth(self):
        self.append(encode_num(len(self)))
        return True

    def op_drop(self):
        self.pop()
        return True

    def op_dup(self):
        if not len(self):
            return False
        self.append(self[-1])
        return True

    def op_nip(self):
        self.pop(-2)
        return True

    def op_over(self):
        if len(self) < 2:
            raise ValueError("Stack op_over method requires minimum of 2 stack items")
        self.append(self[-2])
        return True

    def op_pick(self):
        if not self.is_arithmetic():
            return False
        n = self.pop_as_number()
        if n < 0:
            return False
        self.append(self[-n - 1])
        return True

    def op_roll(self):
        if not self.is_arithmetic():
            return False
        n = self.pop_as_number()
        if n < 0:
            return False
        self.append(self.pop(-n - 1))
        return True

    def op_rot(self):
        self.append(self.pop(-3))
        return True

    def op_swap(self):
        self.append(self.pop(-2))
        return True

    def op_tuck(self):
        if len(self) < 2:
            raise IndexError("Stack op_tuck method requires minimum of 2 stack items")
        self.insert(-2, self[-1])
        return True

    def op_size(self):
        self.append(encode_num(len(self[-1])))
        return True

    def op_equal(self):
        self.append(b'\x01' if self.pop() == self.pop() else b'')
        return True

    def op_equalverify(self):
        self.op_equal()
        return self.op_verify()

    # # 'op_reserved1': unused
    # # 'op_reserved2': unused

    def op_1add(self):
        if not self.is_arithmetic():
            return False
        self.append(encode_num(self.pop_as_number() + 1))
        return True

    def op_1sub(self):
        if not self.is_arithmetic():
            return False
        self.append(encode_num(self.pop_as_number() - 1))
        return True

    def op_negate(self):
        if not self.is_arithmetic():
            return False
        self.append(encode_num(-self.pop_as_number()))
        return True

    def op_abs(self):
        if not self.is_arithmetic():
            return False
        self.append(encode_num(abs(self.pop_as_number())))
        return True

    def op_2mul(self):
        """Double a Script number; this opcode remains disabled in Script evaluation."""
        if not self.is_arithmetic():
            return False
        self.append(encode_num(self.pop_as_number() * 2))
        return True

    def op_2div(self):
        """Halve a Script number toward zero; this opcode remains disabled in Script evaluation."""
        if not self.is_arithmetic():
            return False
        value = self.pop_as_number()
        result = abs(value) // 2
        self.append(encode_num(-result if value < 0 else result))
        return True

    def op_not(self):
        if not self.is_arithmetic():
            return False
        self.append(b'' if _cast_to_bool(self.pop()) else b'\1')
        return True

    def op_0notequal(self):
        if not self.is_arithmetic():
            return False
        self.append(b'\1' if _cast_to_bool(self.pop()) else b'')
        return True

    def op_add(self):
        """
        Add the top 2 numbers of the stack and appends the result on the top of the stack.

        Fails if the top 2 items are not arithmetic or if there are not enough items on the stack.

        :return bool: Operation succeeded
        """

        if not self.is_arithmetic(2):
            return False
        self.append(encode_num(self.pop_as_number() + self.pop_as_number()))
        return True

    def op_sub(self):
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        self.append(encode_num(a - b))
        return True

    def op_mul(self):
        """Multiply Script numbers; this opcode remains disabled in Script evaluation."""
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        self.append(encode_num(a * b))
        return True

    def op_div(self):
        """Divide Script numbers toward zero; this opcode remains disabled in Script evaluation."""
        if not self.is_arithmetic(2):
            return False
        b = decode_num(self[-1])
        if b == 0:
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        result = abs(a) // abs(b)
        self.append(encode_num(-result if (a < 0) != (b < 0) else result))
        return True

    def op_booland(self):
        if not self.is_arithmetic(2):
            return False
        a = self.pop()
        b = self.pop()
        if _cast_to_bool(a) and _cast_to_bool(b):
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_boolor(self):
        if not self.is_arithmetic(2):
            return False
        a = self.pop()
        b = self.pop()
        if _cast_to_bool(a) or _cast_to_bool(b):
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_numequal(self):
        if not self.is_arithmetic(2):
            return False
        if self.pop_as_number() == self.pop_as_number():
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_numequalverify(self):
        if not self.op_numequal():
            return False
        return self.op_verify()

    def op_numnotequal(self):
        if not self.is_arithmetic(2):
            return False
        if self.pop_as_number() != self.pop_as_number():
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_lessthan(self):
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        if a < b:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_greaterthan(self):
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        if a > b:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_lessthanorequal(self):
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        if a <= b:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_greaterthanorequal(self):
        if not self.is_arithmetic(2):
            return False
        b = self.pop_as_number()
        a = self.pop_as_number()
        if a >= b:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    op_numlessthan = op_lessthan
    op_numgreaterthan = op_greaterthan
    op_numlessthanorequal = op_lessthanorequal
    op_numgreaterthanorequal = op_greaterthanorequal

    def op_min(self):
        if not self.is_arithmetic(2):
            return False
        a = self.pop_as_number()
        b = self.pop_as_number()
        self.append(encode_num(a) if a < b else encode_num(b))
        return True

    def op_max(self):
        if not self.is_arithmetic(2):
            return False
        a = self.pop_as_number()
        b = self.pop_as_number()
        self.append(encode_num(a) if a > b else encode_num(b))
        return True

    def op_within(self):
        if not self.is_arithmetic(3):
            return False
        vmax = self.pop_as_number()
        vmin = self.pop_as_number()
        x = self.pop_as_number()
        if vmin <= x < vmax:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_ripemd160(self):
        # self.append(hashlib.new('ripemd160', self.pop()).digest())
        self.append(ripemd160(self.pop()))
        return True

    def op_sha1(self):
        self.append(hashlib.sha1(self.pop()).digest())
        return True

    def op_sha256(self):
        self.append(hashlib.sha256(self.pop()).digest())
        return True

    def op_hash160(self):
        self.append(hash160(self.pop()))
        return True

    def op_hash256(self):
        self.op_sha256()
        self.op_sha256()
        return True

    def op_checksig(self, message, _=None):
        public_key = self.pop()
        signature_bytes = self.pop()
        signature = Signature.parse_bytes(signature_bytes, public_key=public_key)
        signature_message = message(signature, [signature_bytes]) if callable(message) else message
        if signature.verify(signature_message, public_key):
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_checksigverify(self, message, _=None):
        return self.op_checksig(message, None) and self.op_verify()

    def op_checkmultisig(self, message, data=None):
        if not self or len(self[-1]) > 4:
            return False
        n = decode_num(self[-1])
        if n < 0 or n > 20 or len(self) < n + 2:
            return False
        m_index = len(self) - n - 2
        if len(self[m_index]) > 4:
            return False
        m = decode_num(self[m_index])
        if m < 0 or m > n:
            return False
        required_items = m + n + 3  # Includes the historical CHECKMULTISIG dummy item
        if len(self) < required_items:
            return False

        start = len(self) - required_items
        signatures = self[start + 1:start + 1 + m]
        pubkeys_start = start + m + 2
        pubkeys = self[pubkeys_start:pubkeys_start + n]
        del self[start:]

        signature_index = 0
        for key_index, pubkey in enumerate(pubkeys):
            if signature_index == m:
                break
            try:
                signature_bytes = signatures[signature_index]
                signature = Signature.parse_bytes(signature_bytes)
                signature_message = message(signature, signatures) if callable(message) else message
                if signature.verify(signature_message, pubkey):
                    signature_index += 1
            except Exception:
                break
            if m - signature_index > n - key_index - 1:
                break

        if signature_index == m:
            self.append(b'\1')
        else:
            self.append(b'')
        return True

    def op_checkmultisigverify(self, message, data=None):
        return self.op_checkmultisig(message, data) and self.op_verify()

    def op_nop1(self):
        return True

    def op_checklocktimeverify(self, sequence, tx_locktime):
        """
        Implements CHECKLOCKTIMEVERIFY opcode (CLTV) as defined in BIP65.

        CLTV is an absolute timelock and is added to an output locking script. It locks an output until a certain
        time or block.

        :param sequence: Sequence value from the transaction; it must not be 0xffffffff
        :type sequence: int
        :param tx_locktime: The nLocktime value from the transaction in blocks or as Median Time Past timestamp
        :type tx_locktime: int

        :return bool:
        """
        if not self or len(self[-1]) > 5 or tx_locktime is None or sequence == 0xffffffff:
            return False
        locktime = decode_num(self[-1])
        if locktime < 0:
            return False
        if (locktime < 500000000) != (tx_locktime < 500000000):
            return False
        if tx_locktime < locktime:
            return False
        return True

    def op_checksequenceverify(self, sequence=None, version=None):
        """
        Implements CHECKSEQUENCEVERIFY opcode (CSV) as defined in BIP112

        CSV is a relative timelock and is added to an output locking script. It locks an output for a certain number
        of blocks or time.

        The operand remains on the stack. A negative or greater-than-five-byte operand fails. An operand with the
        disable flag set acts as a NOP and does not require transaction context. Otherwise, the transaction version
        and input sequence must be supplied; BIP 68's maturity check is performed separately.

        :param sequence: Input sequence value from the transaction
        :type sequence: int
        :param version: Signed or unsigned 32-bit transaction version; interpreted as unsigned for the version check
        :type version: int

        :return bool:
        """
        if not self or len(self[-1]) > 5:
            return False

        locktime = decode_num(self[-1])
        if locktime < 0:
            return False
        if locktime & SEQUENCE_LOCKTIME_DISABLE_FLAG:
            return True

        if type(sequence) is not int or not 0 <= sequence <= 0xffffffff:
            return False
        if type(version) is not int or not -(1 << 31) <= version <= 0xffffffff:
            return False
        if (version & 0xffffffff) < 2 or sequence & SEQUENCE_LOCKTIME_DISABLE_FLAG:
            return False

        mask = SEQUENCE_LOCKTIME_TYPE_FLAG | SEQUENCE_LOCKTIME_MASK
        locktime_masked = locktime & mask
        sequence_masked = sequence & mask
        if (locktime_masked & SEQUENCE_LOCKTIME_TYPE_FLAG) != (sequence_masked & SEQUENCE_LOCKTIME_TYPE_FLAG):
            return False
        return (locktime_masked & SEQUENCE_LOCKTIME_MASK) <= (sequence_masked & SEQUENCE_LOCKTIME_MASK)

    def op_nop4(self):
        return True

    def op_nop5(self):
        return True

    def op_nop6(self):
        return True

    def op_nop7(self):
        return True

    def op_nop8(self):
        return True

    def op_nop9(self):
        return True

    def op_nop10(self):
        return True

    # # 'op_invalidopcode':


def encode_num(num):
    """
    Encode number as byte used in Script language. Bitcoin specific little endian format with sign for negative
    integers.

    >>> encode_num(0)
    b''
    >>> encode_num(1)
    b'\\x01'
    >>> encode_num(1000)
    b'\\xe8\\x03'
    >>> encode_num(1000000)
    b'@B\\x0f'

    :param num: number to represent
    :type num: int

    :return bytes:
    """
    if num == 0:
        return b''
    abs_num = abs(num)
    negative = num < 0
    length = (num.bit_length() + 7) // 8
    encoded = abs_num.to_bytes(length, byteorder='little')
    if encoded[-1] & 0x80:
        if negative:
            encoded += b'\x80'
        else:
            encoded += b'\0'
    elif negative:
        encoded = encoded[:-1] + (encoded[-1] + 0x80).to_bytes(1, 'big')
    return encoded


def decode_num(encoded):
    """
    Decode byte representation of number used in Script language to integer.

    >>> decode_num(b'')
    0
    >>> decode_num(b'@B\\x0f')
    1000000

    :param encoded: Number to decode
    :type encoded: bytes

    :return int:
    """
    if encoded == b'':
        return 0
    negative = False
    if encoded[-1] & 0x80:
        negative = True
    element = encoded[:-1] + (encoded[-1] & 0x7f).to_bytes(1, 'big')
    num = int.from_bytes(element, 'little')
    if negative:
        return -num
    else:
        return num
