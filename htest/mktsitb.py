"""TSI behavioral testbench: Gf2 CRC-32 validation, commit count freeze on CRC error, beat clamp."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs") or {}
mb = int(k.get("maxBeats", 8))
cc = bool(k.get("crcCheck", True))

(out / f"Tsi{label}Tb.bsv").write_text(f'''package Tsi{label}Tb;

import ConfigReg::*;
import RegIf::*;
import Tsi::*;

(* synthesize *)
module mkTsi{label}Tb(Empty);
  TsiIfc#(8, 32, {mb}) dut <- mkTsi(TsiCfg {{ crcCheck: {str(cc).title()} }});
  Reg#(Bit#(8)) step <- mkConfigReg(0);
  Reg#(Bool) bad <- mkConfigReg(False);
  Reg#(Bool) irqObs <- mkConfigReg(False);
  Reg#(Bit#(32)) gotCrc <- mkConfigReg(0);
  Reg#(Bit#(16)) wdCyc <- mkConfigReg(0);

  rule watchdog;
    wdCyc <= wdCyc + 1;
    if (wdCyc > 500) begin $display("FAIL TIMEOUT TsiTb"); $finish(1); end
  endrule

  rule obs_irq;
    irqObs <= dut.irq;
  endrule

  rule run;
    Bool failNow = False;
    case (step)
      0: noAction;
      1: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'h3, wstrb: 4'hF }});
      end
      2: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h0000_0021, wstrb: 4'hF }}); // 2 beats
      end
      3: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'hDEAD_BEEF, wstrb: 4'hF }});
      end
      4: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h10, write: True, wdata: 32'h2, wstrb: 4'hF }}); // compute CRC
      end
      7: begin
        let cr <- dut.regs.access(RegReq {{ addr: 8'h14, write: False, wdata: 0, wstrb: 4'hF }});
        gotCrc <= cr.rdata;
      end
      8: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: gotCrc ^ 32'h1, wstrb: 4'hF }}); // bad CRC
      end
      9: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h10, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      12: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h18, write: False, wdata: 0, wstrb: 4'hF }});
        if ({str(cc).title()} && (st.rdata[1] != 1'b1 || st.rdata[19:12] != 8'd0)) begin
          $display("FAIL tsi bad crc st=%08h", st.rdata); failNow = True;
        end
      end
      13: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: gotCrc, wstrb: 4'hF }}); // good CRC
      end
      14: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h10, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      17: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h18, write: False, wdata: 0, wstrb: 4'hF }});
        if (!irqObs || st.rdata[1] != 1'b0 || st.rdata[19:12] < 8'd1 || st.rdata[11:4] > 8'd{mb}) begin
          $display("FAIL tsi good st=%08h irq=%b", st.rdata, irqObs); failNow = True;
        end
      end
      default: if (step >= 19) begin
        if (bad || failNow) $finish(1);
        else begin $display("PASS TsiTb"); $finish(0); end
      end
    endcase
    if (failNow) bad <= True;
    step <= step + 1;
  endrule
endmodule

endpackage
''', encoding="utf-8", newline="\n")
