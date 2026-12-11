# McMaster-Carr models

Put SolidWorks models downloaded from McMaster-Carr here, named by part number
(e.g. `91290A115.SLDPRT`). `insert_fasteners(..., mcmaster_pn="91290A115")` uses the
file if it exists; otherwise it inserts a generated stand-in tagged with that part
number so the BOM still points at the right thing to order.
