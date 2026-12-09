package Tsi;

import ConfigReg::*;
import RegIf::*;
import TsiFrame::*;
import TsiRegs::*;

typedef struct {
  Bool crcCheck;
} TsiCfg deriving (Bits, Eq);

interface TsiIfc#(numeric type aw, numeric type dw, numeric type maxBeats);
  interface RegIf#(aw, dw) regs;
  (* always_ready *) method Bool irq;
endinterface

module mkTsi#(TsiCfg cfg)(TsiIfc#(aw, dw, maxBeats))
    provisos (Mul#(TDiv#(dw, 8), 8, dw), Add#(_a, 8, aw), Add#(_w0, 32, dw));

  TsiRegsIfc#(aw, dw) r <- mkTsiRegs;
  Integer nMaxB = valueOf(maxBeats);
  Bit#(16) nmb16 = fromInteger(nMaxB);
  Bit#(8) maxB8 = fromInteger(nMaxB);

  Reg#(Bit#(32)) crcOutR   <- mkConfigReg(0);
  Reg#(Bit#(8))  beatsR    <- mkConfigReg(0);
  Reg#(Bit#(8))  commitR   <- mkConfigReg(0);
  Reg#(Bool)     doneR     <- mkConfigReg(False);
  Reg#(Bool)     crcErrR   <- mkConfigReg(False);
  Reg#(Bool)     lenErrR   <- mkConfigReg(False);

  Reg#(Bool)     cmdP[2] <- mkCReg(2, False);
  Reg#(Bit#(8))  cmdV[2] <- mkCReg(2, 0);

  (* no_implicit_conditions, fire_when_enabled *)
  rule drive_regs;
    r.arch_id_in(32'h0600_008C);
    r.cap_in({ 15'b0, pack(cfg.crcCheck), nmb16 });
    r.version_in(32'h0001_0000);
    r.crc_out_in(crcOutR);
    r.sts_in({ 12'b0, commitR, beatsR, 1'b0, pack(lenErrR), pack(crcErrR), pack(doneR) });
  endrule

  rule step_tsi (cmdP[0]);
    cmdP[0] <= False;
    Bit#(8) c = cmdV[0];
    Bit#(32) calcCrc = tsiCrc32(r.rx_data);
    crcOutR <= calcCrc;
    if (c == 8'h02) begin
      doneR   <= True;
      crcErrR <= False;
      lenErrR <= False;
    end else if (c == 8'h01) begin
      Bit#(8) reqBeats = { 4'b0, r.rx_hdr[7:4] };
      Bit#(8) clamped = clampBeats(reqBeats, maxB8);
      Bool badLen = (reqBeats == 0) || (reqBeats > maxB8);
      Bool badCrc = cfg.crcCheck && (r.rx_crc != calcCrc);
      beatsR  <= clamped;
      lenErrR <= badLen;
      crcErrR <= badCrc;
      doneR   <= True;
      if (!badCrc && !badLen) commitR <= commitR + 1;
    end
  endrule

  interface RegIf regs;
    method ActionValue#(RegRsp#(dw)) access(RegReq#(aw, dw) req);
      Bit#(8) a = truncate(req.addr);
      if (req.write && r.ctrl[0] == 1'b1) begin
        Bit#(32) v = truncate(req.wdata);
        if (a == 8'h10 && v[7:0] != 0) begin
          cmdP[1] <= True;
          cmdV[1] <= v[7:0];
        end
      end
      let rsp <- r.regs.access(req);
      return rsp;
    endmethod
  endinterface

  method Bool irq = doneR && (r.ctrl[1] == 1'b1);
endmodule

endpackage
