// Small drawings of the library, made here point by point. They are decoration: nobody needs them to understand a page.
// Owner: art. The names of Drawing and the functions are used by other pages; drawings may be added. Inventory: web/ART.md.
import { h } from './dom.js'

export type Drawing = 'books' | 'cat' | 'letter' | 'scale' | 'map' | 'lamp' | 'plant' | 'compass' | 'key'
/** Five colours in three steps, a little amber and one ink, the same for the nine drawings. The light always comes from the upper left. */
const INK: Record<string, string> = {
  k: '#2b2433',                                                 // the outline: it holds the shape on white and disappears on graphite
  a: '#9cc9de', b: '#5b9abc', c: '#33637f',                     // mineral blue
  s: '#bfd6ae', t: '#86a679', u: '#4f6e50',                     // sage
  p: '#cdb8dc', q: '#9478ac', r: '#5d4874',                     // plum
  w: '#f7f1e2', x: '#ddd2bb', y: '#b3a48e',                     // paper
  l: '#a08b95', m: '#796473', n: '#4d4052',                     // wood
  o: '#f2d09a', e: '#d09a5c',                                   // amber, only for something small
}
/** Every drawing is 36 points wide and stands on the same shelf, so that several of them are one piece of furniture. */
const PLANK = ['llllllllllllllllllllllllllllllllllll', 'mmmmmmnmmmmmmmmmmmnnmmmmmmmmmmmnmmmm', '.nnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnn.']
const DRAWINGS: Record<Drawing, string[]> = {
  // four books, one of them leaning, and a ribbon
  books: [
    '....................................',
    '....................................',
    '.kkkkkkkk...........................',
    '.kaaaaack...........................',
    '.kabbbbck..oe..kkkkkkk..............',
    '.kcccccck..oe..kssssuk..............',
    '.kaaaaack..oe..kstttuk..............',
    '.kabbbbckkkkkkkkuuuuuk.....kkk......',
    '.kawwwxckkppprkkssssuk....kwxkkk....',
    '.kacccxckkpqqrkkstttuk....kwxxmmkk..',
    '.kawwwxckkrrrrkkswwxuk...kwxxmmmnk..',
    '.kacwcxckkppprkksuuuuk...kwxxmlmnk..',
    '.kawwwxckkpqqrkkswwxuk...kwxlmmmnk..',
    '.kawwwxckkpwxrkksuuxuk..kwxxlmmnk...',
    '.kabbbbckkprrrkkswwxuk..kwxxlmmnk...',
    '.kabbbbckkpwxrkkswwxuk..kwxlmmmnk...',
    '.kabbbbckkprxrkkstttuk.kwxxlmmmnk...',
    '.kabbbbckkpwxrkkstttuk.kwxxlmmnk....',
    '.kabbbbckkpwxrkkstttuk.kwxxlmmnk....',
    '.kabbbbckkpqqrkkstttuk.kwxlmmmnk....',
    '.kabbbbckkpqqrkkstttukkwxxlmmmnk....',
    '.kabbbbckkpqqrkkstttukkwxxlmmnk.....',
    '.kabbbbckkpqqrkkstttukkwxxlmmnk.....',
    '.kcccccckkrrrrkkuuuuukkwxlmmmnk.....',
    '.kaaaaackkppprkkssssukkkxlmmmnk.....',
    '.kabbbbckkpqqrkkstttuk.kkkmmnk......',
    '.kabbbbckkpqqrkkstttuk....kkkk......',
  ],
  // the cat of the library, on its favourite book
  cat: [
    '..........k.........k...............',
    '.........kek.......kwk..............',
    '.........keek.....kwwk..............',
    '........keepekkkkkwpwwk.............',
    '........keeeeewwwwwwwwk.............',
    '.......keeeeeewwwwwwwwwk............',
    '.......keekkeewwwwwkkwwk............',
    '.......keekkeewwwwwkkwwk............',
    '.......keeeeewwpppwwwwwk............',
    '.......kweeewkwwkwwkwwwk............',
    '........kwwwwwkkwkkwwwk.............',
    '.........kkwwwwwwwwwkk..............',
    '..........kabbbabbbbk...............',
    '.........kwwcccbbcccwk..............',
    '.........kwwwwwbcwwwxk....kk........',
    '........kwwwwwwbcwwwwxk..keek.......',
    '........kwwwwwwabwwwwxk..keeek......',
    '........kwwwwwwbwwwwwxxk..keek......',
    '.......kwwwwwwwwwwwwwwxk..kxxk......',
    '.......kwwwwxwwwwxwwwwxxk.kxxk......',
    '.......kwwwwxwwwwxwwwwxxkkxxk.......',
    '.......kwwwwxwwwwxwwwwxxxxxxk.......',
    '.......kxwwwxwwwwxwwwxxxxxxk........',
    '........kkwwkkwwkkwwkkkkkkk.........',
    '....kkkkkkkkkkkkkkkkkkkkkkkkkkkkk...',
    '...kqppppppppppppppppppppppqqqqqk...',
    '....kwxwwxxwwwxxxwwwwxxwwwxxxxxyk...',
  ],
  // an open envelope with its sheet: contributions
  letter: [
    '......kkkkkkkkkkkkkkkkkkkkkkkk......',
    '......kwwwwwwwwwwwwwwwwwwwwwxk......',
    '......kwwwwwwwwwwwwwwwwwwwwwxk......',
    '......kwwwcccccccccwwwwwwwwwxk......',
    '......kwwwcccccwwwwwwwwwwwwwxk......',
    '......kwwwwwwwwwwwwwwwwwwwwwxk......',
    '......kwwwyyyyyyyyyyyyyyywwwxk......',
    '......kwwwwwwwwwwwwwwwwwwwwwxk......',
    '......kwwwyyyyyyyyyyyyywwwwwxk......',
    '..kyyykwwwwwwwwwwwwwwwwwwwwwxkyyyk..',
    '..kkkykwwwyyyyyyyyyyyyyyyywwxkykkk..',
    '..kwwkkwwwwwwwwwwwwwwwwwwwwwxkkwwk..',
    '..kxxwwkwwyyyyyyyyyyyyyywwwwkwwxxk..',
    '..kxxxxwkkwwwwwwwwwwwwwwwwkkwxxxxk..',
    '..kxxxxxwwkwwwwwkkkkwwwwwkwwxxxxxk..',
    '..kxxxxxxxwkkwwkppqqkwwkkwxxxxxxxk..',
    '..kxxxxxxxxwwkkppqqqqkkwwxxxxxxxxk..',
    '..kxxxxxxxxxxwkpqqqqrkwxxxxxxxxxxk..',
    '..kxxxxxxxxyxxkwwqwwrkxxyxxxxxxxxk..',
    '..kxxxxxxyyxxxkwxqwxrkxxxyyxxxxxxk..',
    '..kxxxxxyxxxxxkqwqwqrkxxxxxyxxxxxk..',
    '..kxxxyyxxxxxxxkqrrrkxxxxxxxyyxxxk..',
    '..kxyyxxxxxxxxxxkkkkxxxxxxxxxxyyxk..',
    '..kyxxxxxxxxxxxxxxxxxxxxxxxxxxxxyk..',
    '..kwqqwbbwqqwbbwqqwbbwqqwbbwqqwbbk..',
    '..kqqwbbwqqwbbwqqwbbwqqwbbwqqwbbwk..',
    '..kkkkkkkkkkkkkkkkkkkkkkkkkkkkkkkk..',
  ],
  // a page on one side and a weight on the other: evidence
  scale: [
    '....................................',
    '....................................',
    '.................kkk................',
    '................koeek...............',
    '................keeek...............',
    '................kkkkk.......kkkk....',
    '................kkkkk.kkkkkkmmmm....',
    '...............kkkkkkkmmmmmmkklk....',
    '.........kkkkkklllmmmmkkkkkk..ll....',
    '.....kkkkllllllkkkkkkk.......lkk....',
    '.....mlllkkkkkk.klmnk........k..k...',
    '.....lkkk.......klmnk.......lkeek...',
    '...kkkkk........klmnk.......kabbck..',
    '...kwwwxk.......klmnk......lkabbck..',
    '...kwccxk.......klmnk......lkabbckl.',
    '...kwwwxk.......klmnk.....l.kkkkkkl.',
    '...kwyyxk.......klmnk....kkkkkkkkkkk',
    '..lkwwwxk.......klmnk....kaaabbbbbck',
    '..lkwyxxkl......klmnk.....kbbbbbcck.',
    '.l.kkkkkkl......klmnk......kkkkkkk..',
    'kkkkkkkkkkk.....klmnk...............',
    'kaaabbbbbck.....klmnk...............',
    '.kbbbbbcck....kkkkkkkkk.............',
    '..kkkkkkk....kllmmmmmnnk............',
    '...........kkkkkkkkkkkkkkk..........',
    '..........kllllmmmmmmmnnnnk.........',
    '..........kkkkkkkkkkkkkkkkk.........',
  ],
  // a map in four folds, with a road and a pin: projects and campus
  map: [
    '....................................',
    '......................kkkkk.........',
    '.....................kpqqqrk........',
    '.....................kqwwqrk........',
    '.........kkk.........kqwwqrk........',
    '.......kkwyxkk.......kqqqrrkkk......',
    '....kkkwwwyxxxkkk...kkkqqrkxxxkkk...',
    '..kkwwwwwwyxxxxxxkkkwwkqrrkxxxxxxk..',
    '..kwwwwwwwyxxxxxxxywwwwkqkyxxxxxxk..',
    '..kwwwwwwwyxxxxbbxywwwwkqkyxxxxxxk..',
    '..kwsssswwyxxxxbbxywwwwsksytxxxxxk..',
    '..kwssskwwyxxxxbbbywssssksytxxxxxk..',
    '..kwsskpkwyxxxxbbbywssssssyttxxxxk..',
    '..kwskpqqkyxxbbbxxysssssssyttxxxxk..',
    '..kwskwkwkybbbbbxxysssrrssyttxxxxk..',
    '..kwwwwwwwybbxbxxxrrrrssssyxxxxxxk..',
    '..kwwwwwwbyxxxxxrrysssssswyxxxxxxk..',
    '..kwwwwwwbyrrxrrxxysssswwwyxxxxxxk..',
    '..kwwwwwbrrxxxxxxxywaawawwyxxxxxxk..',
    '..kwwwwrrwyxxxxxxxywaaaaaayxxxxxxk..',
    '..kwwwwbwwybxxxxxxyaaaaaaaybxxxxxk..',
    '..kwwwbbwaybbxxxxxyaaaaaaaybbbxxxk..',
    '..kwwwbbawyxbbxbbbyaaaaaawyxbbbbxk..',
    '..kwwbbwwwyxxxbbbbyaaaawwwyxxxbbxk..',
    '..kwwwwwwkkkxxxxxbyawwwwwkkkxxxxxk..',
    '..kwwwwkk...kkxxxxywwwwkk...kkxxxk..',
    '..kwkkk.......kkkxywkkk.......kkkk..',
  ],
  // a reading lamp on a closed book
  lamp: [
    '....................................',
    '................kkkk................',
    '...............koeek................',
    '............kkkkkkkkkkkk............',
    '..........kkssssttttttttkk..........',
    '.........kssssstttttttttuuk.........',
    '........ksswssttttttttttuuuk........',
    '.......kssswsstttttttttttuuuk.......',
    '.......ksswssttttttttttttuuuk.......',
    '......kssswsttttttttttttttuuuk......',
    '......kssssttttttttttttttuuuuk......',
    '......kkkkkkkkkkkkkkkkkkkkkkkk......',
    '........oooooooklooooooookoo........',
    '.........o.o.o.kmno.o.o.oko.........',
    '...........o...kmn...o...k..........',
    '...............kmn......kek.........',
    '...............kmn.......k..........',
    '...............kmn..................',
    '...............kmn..................',
    '...............kmn..................',
    '..............kklmkk................',
    '............kkllmmnnkk..............',
    '...........klllmmmmnnnk.............',
    '....kkkkkkkkkkkkkkkkkkkkkkkkkkkk....',
    '...kabbbbbbbbbbbbbbbbbbbbbbbbcck....',
    '....kwxwwxxwwwxxxwwwwxxwwwxxxxyk....',
    '....kccccccccccccccccccccccccck.....',
  ],
  // the plant of the window
  plant: [
    '................kkk.................',
    '...............ksstk.....kkk........',
    '........kk.....ksttk...kksstk.......',
    '.......kstkk...ksttk..kssttuk.......',
    '.......ksttskk.ksttk.ksstuuk........',
    '........kttttskksttkksttuuk.........',
    '........kutttttkstukstttuk..........',
    '.........kuutttusttuttuuk..kkk......',
    '..........kkuuutstuttuuk.kksstk.....',
    '......kkkk..kkuustuuukkkkssttuk.....',
    '.....kssstkkk.kkutuk.ksssstttuk.....',
    '.....kuttttssskkutukktttttuuk.......',
    '......kuuttttttsutusttttuukk........',
    '.......kkuuuuttttttttuuukk..........',
    '.........kkkkuuuttuuukkk............',
    '.............kkkutkkk...............',
    '...........kkkkkkkkkkkk.............',
    '..........kaaabbbbbbbcck............',
    '..........kkkkkkkkkkkkkk............',
    '...........kabbbbbbbbck.............',
    '...........kaabbbbbbcck.............',
    '...........kwxwxwxwxwxk.............',
    '...........kxwxwxwxwxyk.............',
    '...........kaabbbbbbcck.............',
    '............kabbbbbbck..............',
    '............kaabbbbcck..............',
    '.............kkkkkkkk...............',
  ],
  // a pocket compass: exploring
  compass: [
    '................kkkk................',
    '...............kl..mk...............',
    '...............kl..mk...............',
    '................kmmk................',
    '...............kkkkkk...............',
    '.............kkkkllkkkk.............',
    '...........kklllllllllmkk...........',
    '..........kklllllkkllmmmkk..........',
    '.........kklllkkxwwwkkmmmkk.........',
    '........kkllkkxxwccwwwkkmmkk........',
    '........kllkkxxwwwwwwrrkkmmk........',
    '.......klllkxywwwwwprrywkmmmk.......',
    '.......kllkxxwwwwwpqrwwwwkmmk.......',
    '.......kllkxwwwwwpqrrwwwwkmnk.......',
    '......kkllxwwwwwpqorwwwwwwnnkk......',
    '......kllkwcwwwwboqrwwwwcwknnk......',
    '......kllkwcwwwabbcwwwwwcwknnk......',
    '......kkllwwwwwabcwwwwwwwwnnkk......',
    '.......kllkwwwabbwwwwwwwwknnk.......',
    '.......klmkwwwbcwwwwwwwwwknnk.......',
    '.......kmmmkwywwwwwwwwywknnnk.......',
    '........kmmkkwwwwwwwwwwkknnk........',
    '........kkmmkkwwwccwwwkknnkk........',
    '.........kkmmmkkwwwwkknnnkk.........',
    '..........kkmmmmnkknnnnnkk..........',
    '...........kkmmnnnnnnnnkk...........',
    '.............kkkknnkkkk.............',
  ],
  // an old key on its cushion: permissions
  key: [
    '....................................',
    '....................................',
    '....................................',
    '....................................',
    '....................................',
    '.....kkkkk..........................',
    '....kaaaabk.........................',
    '...kaakkkabk........................',
    '..kaak...kabk.......................',
    '..kak.....kbkkkkkkkkkkkkkkkkkkkkk...',
    '..kak.....kbeoaaaaaaaaaaaaaaaaaabk..',
    '..kak.....kbeebbbbbbbbbbbbbbbbbbck..',
    '..kab.....kckkkkkkkkkkkkcccckccck...',
    '..kabk...kbck..........kbckkkbck....',
    '...kbbkkkbck...........kbckkkbck....',
    '....kbbbbck............kcccckcck....',
    '.....kkkkk..............kkkk.kk.....',
    '..oe..kkkkkkkkkkkkkkkkkkkkkkkk..oe..',
    '...ekkppppppppqqqqqqqqqqqqqqqqkke...',
    '....kpppprrrrrrrrrrrrrrrrrqqqqrk....',
    '....kppqqqqqqqqqqqqqqqrrqrrqqrrk....',
    '.....kpqqqqqqqqqqqqqqqqqqqqqqrk.....',
    '.....kqqqqqqqqqqqqqqqqqqqqqqrrk.....',
    '....kqqqqqqqqqqqqqqqqqqqqrrrrrrk....',
    '....kqqqqqqqqqqqqqqqqqrrrrrrrrrk....',
    '...ekkrrrrrrrrrrrrrrrrrrrrrrrrkke...',
    '..oe..kkkkkkkkkkkkkkkkkkkkkkkk..oe..',
  ],
}

/** A drawing of `scale` pixels for each point: 36 by 30 points, 108 by 90 pixels if nothing is said. */
export function art(name: Drawing, scale = 3): HTMLElement {
  const rows = [...DRAWINGS[name], ...PLANK], c = h('canvas', { class: 'art', width: String(rows[0].length * scale), height: String(rows.length * scale), 'aria-hidden': 'true' }), g = c.getContext('2d')!
  rows.forEach((row, y) => [...row].forEach((k, x) => { if (INK[k]) { g.fillStyle = INK[k]; g.fillRect(x * scale, y * scale, scale, scale) } }))
  return c
}

export type Ascii = 'shelf' | 'cat' | 'facade'
const PIECES: Record<Ascii, string> = {
  shelf: String.raw`
 ______________________________________________
|  ___  _   __   _          __  ___  _         |
| |   || | |  | | |   __   |  ||   || |  //    |
| | M ||=| |::| | |  /_/|  |::|| - ||=| //  _  |
| | C || | |  | |=|  |_|/  |  ||   || |//  (_) |
|_|_L_||_|_|__|_|_|________|__||_-_||_//__/___\|
|______________________________________________|
| _   ___  __     _   _  __    ___   _   __    |
|| | |   ||  |   | | | ||  |  |   | | | |  |   |
||=| | : ||==|   | | |=||::|  |~~~| | | |::| \ \
|| | | : ||  | _ |=| | ||  |  |   | |=| |  |  \ \
||_|_|___||__|(_)|_|_|_||__|__|___|_|_|_|__|___\_|
|______________________________________________|`,
  cat: String.raw`
            .                .
           /|\______________/|
          / |                \
         |     o        o     |           __
       --|          ..        |--        /  \
       --|         \__/       |--        \_  |
          \__________________/             | |
            |\\\\\\\\\\\\\\\\|             / /
           /        |>        \___________/ /
          |                    \           /
          |   |    |    |                 /
        __|___|____|____|________________/__
       |____________________________________|\
       |   M   C   L      . . . . . . . . . | |
       |____________________________________|/`,
  facade: String.raw`
                         __|>
                        |
                 _______|_______
            ____/_______________\____
       ____/_________________________\____
      /___________________________________\
        | _   _  |  _     _     _  |  _   _ |
        ||_| |_| | / \   / \   / \ | |_| |_||
        | _   _  | | |   | |   | | |  _   _ |
        ||_| |_| | |_|   | |   |_| | |_| |_||
     ___|________|_______|_|_______|________|___
    /___________________________________________\
   /_____________________________________________\ `,
}
/** A piece written with the letters of a keyboard. Its size and colour are the ones of the page (class `ascii`). */
export const ascii = (name: Ascii): HTMLElement => h('pre', { class: 'ascii', 'aria-hidden': 'true' }, PIECES[name].slice(1))
